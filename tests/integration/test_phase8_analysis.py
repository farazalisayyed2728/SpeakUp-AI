import json
from email.message import Message
from io import BytesIO
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from kombu.exceptions import OperationalError

from apps.analysis.models import AIConsent, AnalysisJob
from apps.analysis.services import (
    NoConsent,
    create_analysis_job,
    create_typed_analysis_job,
    process_analysis_job,
)
from apps.recordings.models import ConsentRecord, SessionArtifact
from services.ai.metrics import compute_measured_metrics
from services.ai.providers import (
    FakeProvider,
    GeminiProvider,
    GroqProvider,
    OllamaProvider,
    ProviderError,
)
from services.ai.schema import validate_analysis_feedback


@pytest.mark.django_db
@override_settings(FEATURE_AI_ENABLED=True, AI_PROVIDER="fake", DEBUG=True)
def test_fake_analysis_pipeline_is_idempotent(client, make_user):
    user = make_user(verified=True)
    ConsentRecord.objects.create(
        user=user,
        purpose=ConsentRecord.Purpose.MICROPHONE,
        wording_version="2026-01",
    )
    AIConsent.objects.create(
        user=user,
        provider="fake",
        wording_version="2026-11",
        consented=True,
    )
    client.force_login(user)

    from apps.practice.models import PracticeMode, PracticePrompt
    from apps.practice_sessions.models import PracticeSession
    from apps.practice_sessions.services import create_session

    mode = PracticeMode.objects.create(slug="meeting", name="Meeting", blurb="Practice")
    prompt = PracticePrompt.objects.create(mode=mode, text="Give an update.", difficulty="easy")
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.SPEAK_ALOUD,
        duration_minutes=1,
    )
    upload = client.post(
        reverse("recordings:upload", args=[session.pk]),
        {"audio": SimpleUploadedFile("voice.webm", b"same-audio", content_type="audio/webm")},
    )
    recording = SessionArtifact.objects.get(pk=upload.json()["artifact_id"])
    recording.status = SessionArtifact.Status.STORED
    recording.save(update_fields=["status"])

    response = client.post(reverse("analysis:start", args=[session.pk]))
    assert response.status_code == 202
    first_job = AnalysisJob.objects.get(pk=response.json()["job_id"])
    assert first_job.status == AnalysisJob.Status.COMPLETED
    assert hasattr(first_job, "transcript")
    assert hasattr(first_job, "result")

    duplicate = client.post(reverse("analysis:start", args=[session.pk]))
    assert duplicate.status_code == 202
    assert AnalysisJob.objects.filter(session=session).count() == 1


@pytest.mark.django_db
@override_settings(FEATURE_AI_ENABLED=True, AI_PROVIDER="fake", DEBUG=True)
def test_analysis_requires_separate_consent(make_user):
    user = make_user(verified=True)
    from apps.practice.models import PracticeMode, PracticePrompt
    from apps.practice_sessions.models import PracticeSession
    from apps.practice_sessions.services import create_session

    mode = PracticeMode.objects.create(slug="interview", name="Interview", blurb="Practice")
    prompt = PracticePrompt.objects.create(
        mode=mode, text="Tell me about yourself.", difficulty="easy"
    )
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.SPEAK_ALOUD,
        duration_minutes=1,
    )
    recording = SessionArtifact.objects.create(
        user=user,
        session=session,
        status=SessionArtifact.Status.STORED,
        object_key="recordings/test.ai",
    )
    with pytest.raises(NoConsent):
        create_analysis_job(user=user, recording=recording)


@pytest.mark.django_db
@override_settings(FEATURE_AI_ENABLED=True, AI_PROVIDER="fake", DEBUG=True)
def test_typed_answer_analysis_queue_failure_can_be_retried(client, make_user, monkeypatch):
    from django.utils import timezone

    from apps.practice.models import PracticeMode, PracticePrompt
    from apps.practice_sessions.models import PracticeSession
    from apps.practice_sessions.services import create_session

    user = make_user(verified=True)
    AIConsent.objects.create(
        user=user,
        provider="fake",
        wording_version="2026-11",
        consented=True,
    )
    mode = PracticeMode.objects.create(slug="presentation", name="Presentation", blurb="Practice")
    prompt = PracticePrompt.objects.create(mode=mode, text="Give an update.", difficulty="easy")
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.TYPED,
        duration_minutes=1,
    )
    answer = "I am interested in this role and have experience solving practical problems."
    session.answer_text = answer
    session.status = PracticeSession.Status.COMPLETED
    session.closed_at = timezone.now()
    session.save(update_fields=["answer_text", "status", "closed_at"])

    client.force_login(user)
    with monkeypatch.context() as patch:
        patch.setattr(
            "apps.analysis.views.process_analysis_job_task.apply_async",
            Mock(side_effect=OperationalError("broker unavailable")),
        )
        response = client.post(reverse("analysis:request", args=[session.pk]))
    assert response.status_code == 302
    job = session.analysis_jobs.get()
    assert job.status == AnalysisJob.Status.FAILED
    assert job.error_code == "queue_unavailable"

    retry = client.post(reverse("analysis:retry", args=[job.pk]))
    assert retry.status_code == 302
    job.refresh_from_db()
    assert job.status == AnalysisJob.Status.COMPLETED
    assert job.transcript.text == answer
    assert job.result.feedback["corrections"][0]["original"] in answer

    result_page = client.get(reverse("analysis:result", args=[job.pk]))
    assert result_page.status_code == 200
    assert b"Vocabulary" in result_page.content
    review_page = client.get(reverse("practice:detail", args=[session.pk]))
    assert b"View corrections and suggestions" in review_page.content


@pytest.mark.django_db
@override_settings(FEATURE_AI_ENABLED=True, AI_PROVIDER="fake", DEBUG=True)
def test_queued_job_is_not_processed_after_consent_withdrawal(make_user):
    from django.utils import timezone

    from apps.practice.models import PracticeMode, PracticePrompt
    from apps.practice_sessions.models import PracticeSession
    from apps.practice_sessions.services import create_session

    user = make_user(verified=True)
    consent = AIConsent.objects.create(
        user=user,
        provider="fake",
        wording_version="2026-11",
        consented=True,
    )
    mode = PracticeMode.objects.create(slug="story", name="Story", blurb="Practice")
    prompt = PracticePrompt.objects.create(
        mode=mode, text="Describe an experience.", difficulty="easy"
    )
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.TYPED,
        duration_minutes=1,
    )
    session.answer_text = "A saved answer."
    session.status = PracticeSession.Status.COMPLETED
    session.closed_at = timezone.now()
    session.save(update_fields=["answer_text", "status", "closed_at"])
    job, _ = create_typed_analysis_job(user=user, session=session)

    consent.consented = False
    consent.save(update_fields=["consented"])
    processed = process_analysis_job(job.pk)

    assert processed.status == AnalysisJob.Status.FAILED
    assert processed.error_code == "consent_required"
    assert not hasattr(processed, "transcript")


def test_schema_rejects_html():
    feedback = FakeProvider().analyze_communication("A transcript.")
    feedback["better_answer"] = "<script>alert(1)</script>"
    with pytest.raises(ValueError):
        validate_analysis_feedback(feedback)


def test_schema_rejects_corrections_not_found_in_answer():
    feedback = FakeProvider().analyze_communication("A different answer.")
    with pytest.raises(ValueError, match="does not match"):
        validate_analysis_feedback(feedback, transcript="A different answer.")


def test_gemini_api_key_is_sent_in_header_and_usage_is_captured():
    response = MagicMock()
    response.__enter__.return_value.read.return_value = (
        b'{"usageMetadata":{"promptTokenCount":17,"candidatesTokenCount":23}}'
    )
    provider = GeminiProvider(api_key="test-key", model="gemini-test")

    with patch("services.ai.providers.urllib.request.urlopen", return_value=response) as urlopen:
        provider._post({"contents": []})

    request = urlopen.call_args.args[0]
    assert request.get_header("X-goog-api-key") == "test-key"
    assert "test-key" not in request.full_url
    assert provider.last_usage == {"promptTokenCount": 17, "candidatesTokenCount": 23}


def test_groq_chat_uses_bearer_auth_and_captures_usage():
    response = MagicMock()
    response.__enter__.return_value.read.return_value = (
        b'{"choices":[{"message":{"content":"{}"}}],'
        b'"usage":{"prompt_tokens":17,"completion_tokens":23}}'
    )
    provider = GroqProvider(api_key="test-key", model="groq-test")

    with patch("services.ai.providers.urllib.request.urlopen", return_value=response) as urlopen:
        assert provider.analyze_communication("A transcript.") == {}

    request = urlopen.call_args.args[0]
    assert request.get_header("Authorization") == "Bearer test-key"
    assert "test-key" not in request.full_url
    assert provider.last_usage == {"promptTokenCount": 17, "candidatesTokenCount": 23}


def test_groq_transcription_sends_multipart_audio_and_normalizes_segments():
    response = MagicMock()
    response.__enter__.return_value.read.return_value = (
        b'{"text":"Hello there.","language":"en","segments":'
        b'[{"start":0.0,"end":1.0,"text":"Hello there."}]}'
    )
    provider = GroqProvider(api_key="test-key")

    with patch("services.ai.providers.urllib.request.urlopen", return_value=response) as urlopen:
        transcription = provider.transcribe_audio(b"audio-data", "audio/webm")

    request = urlopen.call_args.args[0]
    assert request.full_url.endswith("/audio/transcriptions")
    assert b'name="model"' in request.data
    assert b"whisper-large-v3-turbo" in request.data
    assert b'filename="recording.webm"' in request.data
    assert b"audio-data" in request.data
    assert transcription["segments"][0]["text"] == "Hello there."


def test_groq_transcription_rejects_unsupported_audio_type():
    provider = GroqProvider(api_key="test-key")
    with pytest.raises(ProviderError, match="Unsupported audio type"):
        provider.transcribe_audio(b"audio-data", "application/octet-stream")


def test_groq_cloudflare_access_denial_is_reported_as_provider_unavailable():
    headers = Message()
    headers["Server"] = "cloudflare"
    error = HTTPError(
        "https://api.groq.com/openai/v1/models",
        403,
        "Forbidden",
        headers,
        BytesIO(b"error code: 1010"),
    )
    provider = GroqProvider(api_key="test-key")

    with patch("services.ai.providers.urllib.request.urlopen", side_effect=error):
        with pytest.raises(ProviderError) as raised:
            provider._request("chat/completions", b"{}", "application/json")

    assert raised.value.code == "provider_unavailable"


def test_ollama_chat_uses_local_endpoint_and_json_output():
    response = MagicMock()
    response.__enter__.return_value.read.return_value = (
        b'{"message":{"content":"{}"},"prompt_eval_count":17,"eval_count":23}'
    )
    provider = OllamaProvider(base_url="http://ollama:11434", model="qwen-test")

    with patch("services.ai.providers.urllib.request.urlopen", return_value=response) as urlopen:
        assert provider.analyze_communication("A transcript.") == {}

    request = urlopen.call_args.args[0]
    payload = json.loads(request.data)
    assert request.full_url == "http://ollama:11434/api/chat"
    assert payload["model"] == "qwen-test"
    assert payload["format"] == "json"
    assert request.get_header("Authorization") is None
    assert provider.last_usage == {"promptTokenCount": 17, "candidatesTokenCount": 23}


def test_ollama_rejects_remote_endpoints_and_audio_inputs():
    provider = OllamaProvider(base_url="https://api.groq.com")
    with pytest.raises(ProviderError, match="local HTTP endpoint"):
        provider.analyze_communication("A transcript.")
    with pytest.raises(ProviderError, match="typed answers only"):
        provider.transcribe_audio(b"audio-data", "audio/webm")


def test_measured_metrics_are_computed():
    metrics = compute_measured_metrics(
        "Um I have um experience.",
        [{"start": 0.0, "end": 3.0, "text": "Um I have um experience."}],
    )
    assert metrics["filler_words"] == 2
    assert metrics["word_count"] == 5
    assert metrics["words_per_minute"] == 100.0
