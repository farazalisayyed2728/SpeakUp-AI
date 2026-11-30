import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from apps.analysis.models import AIConsent, AnalysisJob
from apps.analysis.services import (
    NoConsent,
    create_analysis_job,
)
from apps.recordings.models import ConsentRecord, SessionArtifact
from services.ai.metrics import compute_measured_metrics
from services.ai.providers import FakeProvider
from services.ai.schema import validate_analysis_feedback


@pytest.mark.django_db
@override_settings(FEATURE_AI_ENABLED=True, AI_PROVIDER="fake")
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
@override_settings(FEATURE_AI_ENABLED=True)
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


def test_schema_rejects_html():
    feedback = FakeProvider().analyze_communication("A transcript.")
    feedback["better_answer"] = "<script>alert(1)</script>"
    with pytest.raises(ValueError):
        validate_analysis_feedback(feedback)


def test_measured_metrics_are_computed():
    metrics = compute_measured_metrics(
        "Um I have um experience.",
        [{"start": 0.0, "end": 3.0, "text": "Um I have um experience."}],
    )
    assert metrics["filler_words"] == 2
    assert metrics["word_count"] == 5
    assert metrics["words_per_minute"] == 100.0
