import logging

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from apps.notifications.models import Notification
from apps.recordings.models import SessionArtifact
from apps.recordings.storage import memory_storage
from services.ai.metrics import compute_measured_metrics
from services.ai.providers import (
    FakeProvider,
    GeminiProvider,
    GroqProvider,
    OllamaProvider,
    ProviderError,
)
from services.ai.schema import validate_analysis_feedback
from services.speech import merge_segments

from .models import AIConsent, AIUsageRecord, AnalysisJob, AnalysisResult, Transcript

ANALYSIS_VERSION = "v2"
MAX_JOB_ATTEMPTS = 3
logger = logging.getLogger(__name__)


class AnalysisUnavailable(Exception):
    pass


class QuotaReached(AnalysisUnavailable):
    pass


class NoConsent(AnalysisUnavailable):
    pass


def analysis_configuration_error():
    if not getattr(settings, "FEATURE_AI_ENABLED", False):
        return "AI analysis is currently disabled."
    provider = getattr(settings, "AI_PROVIDER", "fake")
    if provider == "gemini":
        if not getattr(settings, "GEMINI_API_KEY", ""):
            return "AI feedback is unavailable because the provider is not configured."
        if (
            getattr(settings, "AI_INPUT_PRICE_MICRODOLLARS_PER_MILLION", 0) <= 0
            or getattr(settings, "AI_OUTPUT_PRICE_MICRODOLLARS_PER_MILLION", 0) <= 0
        ):
            return "AI usage is paused until current provider pricing is configured."
    elif provider == "groq":
        if not getattr(settings, "GROQ_API_KEY", ""):
            return "AI feedback is unavailable because the provider is not configured."
    elif provider == "ollama":
        if not getattr(settings, "OLLAMA_BASE_URL", "") or not getattr(
            settings, "OLLAMA_MODEL", ""
        ):
            return "Local AI feedback is unavailable because Ollama is not configured."
    elif provider == "fake" and not getattr(settings, "DEBUG", False):
        return "The development-only AI provider cannot be used in production."
    elif provider != "fake":
        return "The configured AI provider is unsupported."
    return ""


def purge_recording_derived_data(recording):
    AnalysisResult.objects.filter(job__recording=recording).delete()
    Transcript.objects.filter(job__recording=recording).delete()
    AnalysisJob.objects.filter(recording=recording).delete()


def get_provider():
    provider_name = getattr(settings, "AI_PROVIDER", "fake")
    if provider_name == "gemini":
        return GeminiProvider(model=getattr(settings, "GEMINI_MODEL", None))
    if provider_name == "groq":
        return GroqProvider(
            model=getattr(settings, "GROQ_MODEL", None),
            transcription_model=getattr(settings, "GROQ_TRANSCRIPTION_MODEL", None),
        )
    if provider_name == "ollama":
        return OllamaProvider(
            base_url=getattr(settings, "OLLAMA_BASE_URL", None),
            model=getattr(settings, "OLLAMA_MODEL", None),
        )
    if provider_name == "fake":
        return FakeProvider()
    raise AnalysisUnavailable("The configured AI provider is unsupported.")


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
    configuration_error = analysis_configuration_error()
    if configuration_error:
        raise AnalysisUnavailable(configuration_error)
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
        raise AnalysisUnavailable("The daily AI spending limit has been reached.")
    if monthly >= getattr(settings, "AI_MONTHLY_BUDGET_MICRODOLLARS", 300_000_000):
        raise AnalysisUnavailable("The monthly AI spending limit has been reached.")


def create_analysis_job(*, user, recording):
    if recording.user_id != user.pk:
        raise AnalysisUnavailable("Recording is unavailable.")
    if getattr(settings, "AI_PROVIDER", "fake") == "ollama":
        raise AnalysisUnavailable("Local Ollama coaching currently supports typed answers only.")
    return _create_job(
        user=user,
        session=recording.session,
        recording=recording,
        input_type="audio",
    )


def create_typed_analysis_job(*, user, session):
    if session.user_id != user.pk:
        raise AnalysisUnavailable("Session is unavailable.")
    if session.style != "typed" or session.status != "completed":
        raise AnalysisUnavailable("Only completed typed answers can be analysed.")
    if not session.answer_text.strip():
        raise AnalysisUnavailable("Write an answer before requesting feedback.")
    return _create_job(
        user=user,
        session=session,
        input_type="typed",
        source_text=session.answer_text,
    )


def _create_job(*, user, session, input_type, recording=None, source_text=""):
    configuration_error = analysis_configuration_error()
    if configuration_error:
        raise AnalysisUnavailable(configuration_error)
    consent = AIConsent.objects.filter(user=user, consented=True, withdrawn_at__isnull=True).first()
    if consent is None or consent.provider != getattr(settings, "AI_PROVIDER", "fake"):
        raise NoConsent
    idempotency_part = f"recording:{recording.pk}" if recording else "typed"
    provider_name = getattr(settings, "AI_PROVIDER", "fake")
    idempotency_key = f"analysis:{session.pk}:{idempotency_part}:{provider_name}:{ANALYSIS_VERSION}"
    existing = AnalysisJob.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        if existing.status == AnalysisJob.Status.FAILED:
            if existing.attempts >= MAX_JOB_ATTEMPTS:
                raise AnalysisUnavailable("Analysis has reached its retry limit.")
            check_global_budget()
            existing.status = AnalysisJob.Status.QUEUED
            existing.error_code = ""
            existing.error_message = ""
            existing.stage = ""
            existing.save(
                update_fields=["status", "error_code", "error_message", "stage", "updated_at"]
            )
        return existing, False

    check_quotas(user)
    check_global_budget()
    job, created = AnalysisJob.objects.get_or_create(
        idempotency_key=idempotency_key,
        defaults={
            "user": user,
            "session": session,
            "recording": recording,
            "input_type": input_type,
            "source_text": source_text,
            "provider": getattr(settings, "AI_PROVIDER", "fake"),
            "analysis_version": ANALYSIS_VERSION,
        },
    )
    return job, created


def _usage(job, provider, status, latency_ms, input_tokens=0, output_tokens=0):
    input_rate = getattr(settings, "AI_INPUT_PRICE_MICRODOLLARS_PER_MILLION", 0)
    output_rate = getattr(settings, "AI_OUTPUT_PRICE_MICRODOLLARS_PER_MILLION", 0)
    estimated_cost = (
        input_tokens * input_rate + output_tokens * output_rate + 999_999
    ) // 1_000_000
    AIUsageRecord.objects.create(
        user=job.user,
        job=job,
        provider=provider.provider_name,
        model=provider.model_name,
        status=status,
        latency_ms=latency_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_microdollars=estimated_cost,
    )


def _record_provider_usage(job, provider, status, latency_ms):
    usage = getattr(provider, "last_usage", {})
    _usage(
        job,
        provider,
        status,
        latency_ms,
        input_tokens=int(usage.get("promptTokenCount", 0)),
        output_tokens=int(usage.get("candidatesTokenCount", 0)),
    )


def process_analysis_job(job_id):
    job = (
        AnalysisJob.objects.select_related("recording", "session", "user").filter(pk=job_id).first()
    )
    if job is None or job.status == AnalysisJob.Status.COMPLETED:
        return None
    if not getattr(settings, "FEATURE_AI_ENABLED", False):
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "disabled"
        job.error_message = "AI analysis is currently unavailable."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
        return job
    if not AIConsent.objects.filter(
        user=job.user,
        provider=job.provider,
        consented=True,
        withdrawn_at__isnull=True,
    ).exists():
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "consent_required"
        job.error_message = "AI consent is no longer active."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
        return job

    if job.attempts >= MAX_JOB_ATTEMPTS:
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "retry_limit"
        job.error_message = "Analysis could not be completed after several attempts."
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
        return job

    provider = None
    try:
        job.attempts += 1
        job.save(update_fields=["attempts", "updated_at"])
        check_global_budget()
        provider = get_provider()
        job.provider = provider.provider_name
        job.model = provider.model_name
        job.save(update_fields=["provider", "model", "updated_at"])
        transcript = Transcript.objects.filter(job=job).first()
        if transcript is None:
            if job.input_type == "typed":
                text = job.source_text.strip()
                segments = []
                language = "en"
            else:
                if job.recording is None or job.recording.status == SessionArtifact.Status.DELETED:
                    raise ProviderError("invalid_input", "Recording was deleted")
                if not memory_storage.exists(job.recording.object_key):
                    raise ProviderError("invalid_input", "Recording is unavailable")

                job.status = AnalysisJob.Status.TRANSCRIBING
                job.stage = "Transcribing"
                job.save(update_fields=["status", "stage", "updated_at"])
                audio, stored_type = memory_storage.get(job.recording.object_key)
                content_type = job.recording.detected_type or stored_type
                started = timezone.now()
                transcription = provider.transcribe_audio(audio, content_type)
                latency = int((timezone.now() - started).total_seconds() * 1000)
                text, segments = merge_segments(transcription.get("segments", []))
                if not text:
                    text = str(transcription.get("text", "")).strip()
                language = str(transcription.get("language", "en"))[:20]
                _record_provider_usage(job, provider, "success", latency)
            if not text:
                raise ProviderError("schema", "Transcript was empty")
            transcript = Transcript.objects.create(
                job=job,
                text=text,
                segments=segments,
                language=language,
            )
        else:
            text = transcript.text
            segments = transcript.segments

        job.status = AnalysisJob.Status.ANALYSING
        job.stage = "Analysing"
        job.save(update_fields=["status", "stage", "updated_at"])
        started = timezone.now()
        raw_feedback = provider.analyze_communication(text, getattr(job.session, "prompt_text", ""))
        latency = int((timezone.now() - started).total_seconds() * 1000)
        feedback = validate_analysis_feedback(raw_feedback, transcript=text)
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
        _record_provider_usage(job, provider, "success", latency)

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
        if provider is not None:
            _record_provider_usage(job, provider, "failed", 0)
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    except AnalysisUnavailable as error:
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "unavailable"
        job.error_message = str(error)
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    except ValueError:
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "schema"
        job.error_message = "AI feedback could not be validated."
        if provider is not None:
            _record_provider_usage(job, provider, "failed", 0)
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    except Exception as error:
        logger.error("Analysis job %s failed with %s", job.pk, type(error).__name__)
        job.status = AnalysisJob.Status.FAILED
        job.error_code = "provider_unavailable"
        job.error_message = "AI feedback is temporarily unavailable."
        if provider is not None:
            _record_provider_usage(job, provider, "failed", 0)
        job.save(update_fields=["status", "error_code", "error_message", "updated_at"])
    return job
