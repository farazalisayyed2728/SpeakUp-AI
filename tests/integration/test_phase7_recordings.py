import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.recordings.models import ConsentRecord, SessionArtifact


@pytest.mark.django_db
def test_upload_requires_microphone_consent(client, make_user):
    user = make_user(verified=True)
    client.force_login(user)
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
    response = client.post(
        reverse("recordings:upload", args=[session.pk]),
        {"audio": SimpleUploadedFile("voice.webm", b"audio-data", content_type="audio/webm")},
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_consent_allows_upload_and_duplicate_checksum(client, make_user):
    user = make_user(verified=True)
    ConsentRecord.objects.create(
        user=user,
        purpose=ConsentRecord.Purpose.MICROPHONE,
        wording_version="2026-01",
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
    data = {"audio": SimpleUploadedFile("voice.webm", b"same-audio", content_type="audio/webm")}
    first = client.post(reverse("recordings:upload", args=[session.pk]), data)
    data = {"audio": SimpleUploadedFile("renamed.webm", b"same-audio", content_type="audio/webm")}
    second = client.post(reverse("recordings:upload", args=[session.pk]), data)
    assert first.status_code == 202
    assert second.status_code == 200
    assert SessionArtifact.objects.filter(user=user).count() == 1
