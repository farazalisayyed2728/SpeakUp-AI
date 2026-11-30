from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from apps.notifications.models import Notification
from apps.recordings.models import SessionArtifact
from apps.recordings.storage import memory_storage
from services.ai.metrics import compute_measured_metrics
from services.ai.providers import FakeProvider, GeminiProvider, ProviderError
from services.ai.schema import validate_analysis_feedback
from services.speech import merge_segments

from .models import AIConsent, AIUsageRecord, AnalysisJob, AnalysisResult, Transcript

ANALYSIS_VERSION = "v1"


class AnalysisUnavailable(Exception):
    pass


class QuotaReached(AnalysisUnavailable):
    pass


class NoConsent(AnalysisUnavailable):
    pass


def purge_recording_derived_data(recording):
    AnalysisResult.objects.filter(job__recording=recording).delete()
    Transcript.objects.filter(job__recording=recording).delete()
    AnalysisJob.objects.filter(recording=recording).delete()


def get_provider():
    provider_name = getattr(settings, "AI_PROVIDER", "fake")
    if provider_name == "gemini":
        return GeminiProvider(model=getattr(settings, "GEMINI_MODEL", None))
    return FakeProvider()


def check_quotas(user):
    now = timezone.now()
    daily_count = AnalysisJob.objects.filter(user=user, created_at__date=now.date()).count()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly_count = AnalysisJob.objects.filter(user=user, created_at__gte=month_start).count()
    if daily_count >= getattr(settings, "AI_DAILY_ANALYSIS_LIMIT", 10):
        raise QuotaReached
    if monthly_count >= getattr(settings, "AI_MONTHLY_ANALYSIS_LIMIT", 100):
        raise QuotaReached


def check_global_budget():
    now = timezone.now()
    daily = (
        AIUsageRecord.objects.filter(created_at__date=now.date()).aggregate(
            total=Sum("estimated_cost_microdollars")
        )["total"]
        or 0
    )
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    monthly = (
        AIUsageRecord.objects.filter(created_at__gte=month_start).aggregate(
            total=Sum("estimated_cost_microdollars")
        )["total"]
        or 0
    )
    if daily >= getattr(settings, "AI_DAILY_BUDGET_MICRODOLLARS", 10_000_000):
        raise AnalysisUnavailable
    if monthly >= getattr(settings, "AI_MONTHLY_BUDGET_MICRODOLLARS", 300_000_000):
        raise AnalysisUnavailable


def create_analysis_job(*, user, recording):
    if not getattr(settings, "FEATURE_AI_ENABLED", False):
        raise AnalysisUnavailable
    consent = AIConsent.objects.filter(user=user, withdrawn_at__isnull=True).first()
    if consent is None:
        raise NoConsent
    check_quotas(user)
    check_global_budget()
    idempotency_key = f"analysis:{recording.session_id}:{recording.pk}:{ANALYSIS_VERSION}"
    job, created = AnalysisJob.objects.get_or_create(
        idempotency_key=idempotency_key,
        defaults={
            "user": user,
            "session": recording.session,
            "recording": recording,
            "provider": getattr(settings, "AI_PROVIDER", "fake"),
            "analysis_version": ANALYSIS_VERSION,
        },
    )
    if not created:
        if job.status == AnalysisJob.Status.FAILED:
            job.status = AnalysisJob.Status.QUEUED
            job.error_code = ""
            job.error_message = ""
            job.stage = ""
            job.save(update_fields=["status", "error_code", "error_message", "stage", "updated_at"])
    return job, created


def _usage(job, provider, status, latency_ms, input_tokens=0, output_tokens=0):
    AIUsageRecord.objects.create(
        user=job.user,
        job=job,
        provider=provider.provider_name,
        model=provider.model_name,
        status=status,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_microdollars=0,
    )


def process_analysis_job(job_id):
    job = (
        AnalysisJob.objects.select_related("recording", "session", "user")
        .filter(pk=job_id)
        .first()
    )
    if job is None or job.status == AnalysisJob.Status.COMPLETED:
        return None
    if not getattr(settings, "FEATURE_AI_ENABLED", False):
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "disabled"
        job.error_message = "AI analysis is currently unavailable."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
        return job

    provider = get_provider()
    job.provider = provider.provider_name
    job.model = provider.model_name
    job.attempts += 1
    job.save(update_fields=["provider", "model", "attempts", "updated_at"])

    try:
        if job.recording.status == SessionArtifact.Status.DELETED:
            raise ProviderError("invalid_input", "Recording was deleted")
        if not memory_storage.exists(job.recording.object_key):
            raise ProviderError("invalid_input", "Recording is unavailable")

        content_type = job.recording.detected_type or "application/octet-stream"
        job.status = AnalysisJob.Status.NORMALISING
        job.stage = "Preparing audio"
        job.save(update_fields=["status", "stage", "updated_at"])

        job.status = AnalysisJob.Status.TRANSCRIBING
        job.stage = "Transcribing"
        job.save(update_fields=["status", "stage", "updated_at"])
        audio = memory_storage.objects[job.recording.object_key][0]
        started = timezone.now()
        transcription = provider.transcribe_audio(audio, content_type)
        latency = int((timezone.now() - started).total_seconds() * 1000)
        text, segments = merge_segments(transcription.get("segments", []))
        if not text:
            text = str(transcription.get("text", "")).strip()
        if not text:
            raise ProviderError("schema", "Transcript was empty")
        Transcript.objects.update_or_create(
            job=job,
            defaults={
                "text": text,
                "segments": segments,
                "language": str(transcription.get("language", "en"))[:20],
            },
        )
        _usage(job, provider, "success", latency)

        job.status = AnalysisJob.Status.ANALYSING
        job.stage = "Analysing"
        job.save(update_fields=["status", "stage", "updated_at"])
        started = timezone.now()
        raw_feedback = provider.analyze_communication(
            text, getattr(job.session, "prompt_text", "")
        )
        latency = int((timezone.now() - started).total_seconds() * 1000)
        feedback = validate_analysis_feedback(raw_feedback)
        metrics = compute_measured_metrics(text, segments)
        AnalysisResult.objects.update_or_create(
            job=job,
            defaults={
                "feedback": feedback,
                "measured_metrics": metrics,
                "limitations": feedback["limitations"],
                "provider": provider.provider_name,
                "model": provider.model_name,
            },
        )
        _usage(job, provider, "success", latency)

        job.status = AnalysisJob.Status.COMPLETED
        job.stage = "Completed"
        job.error_code = ""
        job.error_message = ""
        job.completed_at = timezone.now()
        job.save(
            update_fields=[
                "status",
                "stage",
                "error_code",
                "error_message",
                "completed_at",
                "updated_at",
            ]
        )
        Notification.objects.create(
            user=job.user,
            kind="analysis_ready",
            title="AI feedback is ready",
            body="Your transcript, measured metrics and practice feedback are available.",
            link=f"/analysis/{job.pk}/",
        )
    except ProviderError as error:
        job.status = AnalysisJob.Status.FAILED
        job.error_code = error.code
        job.error_message = "AI feedback is temporarily unavailable."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    except ValueError:
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "schema"
        job.error_message = "AI feedback could not be validated."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    except Exception:
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "provider_unavailable"
        job.error_message = "AI feedback is temporarily unavailable."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    return job
