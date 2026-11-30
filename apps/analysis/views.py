from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.recordings.models import SessionArtifact

from .models import AIConsent, AnalysisJob
from .services import (
    NoConsent,
    QuotaReached,
    create_analysis_job,
)
from .tasks import process_analysis_job_task

AI_CONSENT_VERSION = "2026-11"


@login_required
@require_http_methods(["GET", "POST"])
def consent_view(request):
    consent, _ = AIConsent.objects.get_or_create(
        user=request.user,
        defaults={"provider": "gemini", "wording_version": AI_CONSENT_VERSION},
    )
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "agree":
            consent.withdrawn_at = None
            consent.wording_version = AI_CONSENT_VERSION
            consent.save(update_fields=["withdrawn_at", "wording_version"])
        elif action == "withdraw":
            from django.utils import timezone

            consent.withdrawn_at = timezone.now()
            consent.save(update_fields=["withdrawn_at"])
    return render(
        request,
        "analysis/consent.html",
        {"consent": consent, "consent_version": AI_CONSENT_VERSION},
    )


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
        return JsonResponse(
            {"error": "The AI analysis quota has been reached."}, status=429
        )
    except Exception:
        return JsonResponse(
            {"error": "AI feedback is temporarily unavailable."}, status=503
        )
    if job.status != AnalysisJob.Status.COMPLETED:
        process_analysis_job_task.apply_async(args=[job.pk], queue="heavy")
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
    if job.status != AnalysisJob.Status.COMPLETED or result is None:
        raise Http404
    return render(
        request,
        "analysis/result.html",
        {"job": job, "transcript": transcript, "result": result},
    )


@login_required
@require_POST
def retry_view(request, job_id):
    job = get_object_or_404(AnalysisJob, pk=job_id, user=request.user)
    if job.status != AnalysisJob.Status.FAILED:
        return redirect("analysis:result", job_id=job.pk)
    job.status = AnalysisJob.Status.QUEUED
    job.stage = ""
    job.error_code = ""
    job.error_message = ""
    job.save(update_fields=["status", "stage", "error_code", "error_message", "updated_at"])
    process_analysis_job_task.apply_async(args=[job.pk], queue="heavy")
    return redirect("analysis:result", job_id=job.pk)
