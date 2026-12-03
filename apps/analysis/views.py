import logging

from celery.exceptions import CeleryError
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from kombu.exceptions import OperationalError as KombuOperationalError

from apps.recordings.models import SessionArtifact

from .models import AIConsent, AnalysisJob
from .services import (
    AnalysisUnavailable,
    NoConsent,
    QuotaReached,
    analysis_configuration_error,
    create_analysis_job,
    create_typed_analysis_job,
)
from .tasks import process_analysis_job_task

AI_CONSENT_VERSION = "2026-11"
logger = logging.getLogger(__name__)


def _enqueue_job(request, job):
    try:
        process_analysis_job_task.apply_async(args=[job.pk], queue="heavy")
    except (CeleryError, KombuOperationalError, OSError) as error:
        logger.error("Could not enqueue AI analysis job %s (%s)", job.pk, type(error).__name__)
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "queue_unavailable"
        job.error_message = "Analysis could not be queued. Please retry."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
        messages.error(request, job.error_message)
        return False
    return True


@login_required
@require_http_methods(["GET", "POST"])
def consent_view(request):
    consent, _ = AIConsent.objects.get_or_create(
        user=request.user,
        defaults={
            "provider": settings.AI_PROVIDER,
            "wording_version": AI_CONSENT_VERSION,
        },
    )
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "agree":
            consent.withdrawn_at = None
            consent.wording_version = AI_CONSENT_VERSION
            consent.provider = settings.AI_PROVIDER
            consent.consented = True
            consent.save(update_fields=["withdrawn_at", "wording_version", "provider", "consented"])
        elif action == "withdraw":
            from django.utils import timezone

            consent.withdrawn_at = timezone.now()
            consent.consented = False
            consent.save(update_fields=["withdrawn_at", "consented"])
        next_path = request.POST.get("next", "")
        if next_path.startswith("/") and not next_path.startswith("//"):
            return redirect(next_path)
        return redirect("analysis:consent")
    return render(
        request,
        "analysis/consent.html",
        {
            "consent": consent,
            "consent_version": AI_CONSENT_VERSION,
            "provider": settings.AI_PROVIDER,
            "model": {
                "gemini": settings.GEMINI_MODEL,
                "groq": settings.GROQ_MODEL,
                "ollama": settings.OLLAMA_MODEL,
            }.get(settings.AI_PROVIDER, ""),
            "next": request.GET.get("next", ""),
        },
    )


@login_required
@require_POST
def request_session_analysis_view(request, session_id):
    from apps.practice_sessions.models import PracticeSession

    session = get_object_or_404(PracticeSession, pk=session_id, user=request.user)
    if not AIConsent.objects.filter(
        user=request.user, consented=True, withdrawn_at__isnull=True
    ).exists():
        consent_url = reverse("analysis:consent")
        next_path = reverse("practice:detail", args=[session.pk])
        return redirect(f"{consent_url}?{urlencode({'next': next_path})}")
    try:
        if session.style == "typed":
            job, _ = create_typed_analysis_job(user=request.user, session=session)
        else:
            recording = (
                SessionArtifact.objects.filter(
                    user=request.user,
                    session=session,
                    status=SessionArtifact.Status.STORED,
                )
                .order_by("-created_at", "-pk")
                .first()
            )
            if recording is None:
                messages.error(
                    request,
                    "No uploaded recording was found. Timer-only practice cannot be transcribed.",
                )
                return redirect("practice:detail", session_id=session.pk)
            job, _ = create_analysis_job(user=request.user, recording=recording)
    except NoConsent:
        return redirect("analysis:consent")
    except QuotaReached:
        messages.error(request, "Your AI analysis quota has been reached. Please try again later.")
        return redirect("practice:detail", session_id=session.pk)
    except AnalysisUnavailable as error:
        messages.error(request, str(error) or "AI coaching is currently unavailable.")
        return redirect("practice:detail", session_id=session.pk)
    if job.status != AnalysisJob.Status.COMPLETED:
        _enqueue_job(request, job)
    return redirect("analysis:result", job_id=job.pk)


@login_required
@require_POST
def start_view(request, session_id):
    recording = (
        SessionArtifact.objects.filter(
            user=request.user,
            session_id=session_id,
            status=SessionArtifact.Status.STORED,
        )
        .order_by("-created_at", "-pk")
        .first()
    )
    if recording is None:
        return JsonResponse({"error": "A stored recording is required."}, status=400)
    try:
        job, _ = create_analysis_job(user=request.user, recording=recording)
    except NoConsent:
        return JsonResponse(
            {"error": "You must consent before AI can analyse this recording."}, status=403
        )
    except QuotaReached:
        return JsonResponse({"error": "The AI analysis quota has been reached."}, status=429)
    except AnalysisUnavailable:
        return JsonResponse({"error": "AI feedback is temporarily unavailable."}, status=503)
    if job.status != AnalysisJob.Status.COMPLETED:
        if not _enqueue_job(request, job):
            return JsonResponse(
                {"error": job.error_message, "job_id": job.pk},
                status=503,
            )
    return JsonResponse(
        {
            "job_id": job.pk,
            "status": job.status,
            "status_url": f"/analysis/{job.pk}/status/",
        },
        status=202,
    )


@login_required
@require_GET
def status_view(request, job_id):
    job = get_object_or_404(AnalysisJob, pk=job_id, user=request.user)
    return JsonResponse(
        {
            "job_id": job.pk,
            "status": job.status,
            "stage": job.stage,
            "error_code": job.error_code if job.status == AnalysisJob.Status.FAILED else "",
        }
    )


@login_required
@require_GET
def result_view(request, job_id):
    job = get_object_or_404(
        AnalysisJob.objects.select_related("recording", "session"),
        pk=job_id,
        user=request.user,
    )
    transcript = getattr(job, "transcript", None)
    result = getattr(job, "result", None)
    feedback = result.feedback if result else {}
    return render(
        request,
        "analysis/result.html",
        {
            "job": job,
            "transcript": transcript,
            "result": result,
            "feedback_sections": [
                (feedback.get("vocabulary", []), "Vocabulary"),
                (feedback.get("clarity", []), "Clarity"),
                (feedback.get("relevance", []), "Relevance"),
                (feedback.get("completeness", []), "Completeness"),
            ],
        },
    )


@login_required
@require_POST
def retry_view(request, job_id):
    job = get_object_or_404(AnalysisJob, pk=job_id, user=request.user)
    if job.status != AnalysisJob.Status.FAILED:
        return redirect("analysis:result", job_id=job.pk)
    configuration_error = analysis_configuration_error()
    if configuration_error:
        messages.error(request, configuration_error)
        return redirect("analysis:result", job_id=job.pk)
    if job.attempts >= 3:
        messages.error(request, "This analysis has reached its retry limit.")
        return redirect("analysis:result", job_id=job.pk)
    if not AIConsent.objects.filter(
        user=request.user,
        provider=settings.AI_PROVIDER,
        consented=True,
        withdrawn_at__isnull=True,
    ).exists():
        return redirect("analysis:consent")
    job.status = AnalysisJob.Status.QUEUED
    job.stage = ""
    job.error_code = ""
    job.error_message = ""
    job.save(update_fields=["status", "stage", "error_code", "error_message", "updated_at"])
    _enqueue_job(request, job)
    return redirect("analysis:result", job_id=job.pk)
