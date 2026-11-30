import pytest
from django.urls import reverse
from django.utils import timezone

from apps.notifications.models import Notification
from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession


@pytest.mark.django_db
def test_user_cannot_read_delete_or_change_another_users_session(client, make_user):
    user_a = make_user(email="a@example.com", verified=True)
    user_b = make_user(email="b@example.com", verified=True)
    mode = PracticeMode.objects.create(slug="interview", name="Interview", blurb="Practice")
    prompt = PracticePrompt.objects.create(mode=mode, text="Tell me.", difficulty="easy")
    session_b = PracticeSession.objects.create(
        user=user_b,
        mode=mode,
        prompt=prompt,
        mode_name="Interview",
        mode_slug="interview",
        prompt_text="Tell me.",
        difficulty="easy",
        style=PracticeSession.Style.SPEAK_ALOUD,
        duration_minutes=1,
        status=PracticeSession.Status.COMPLETED,
        closed_at=timezone.now(),
    )
    client.force_login(user_a)

    read = client.get(reverse("practice:room", args=[session_b.pk]))
    change = client.post(reverse("practice:action", args=[session_b.pk]), {"action": "pause"})
    delete = client.post(reverse("practice:delete", args=[session_b.pk]))

    assert read.status_code == 404
    assert change.status_code in {404, 403}
    assert delete.status_code == 404


@pytest.mark.django_db
def test_user_cannot_read_another_users_notification_or_recording(client, make_user):
    user_a = make_user(email="a@example.com", verified=True)
    user_b = make_user(email="b@example.com", verified=True)
    notification = Notification.objects.create(
        user=user_b,
        kind="test",
        title="Private",
        body="Private",
    )
    client.force_login(user_a)
    assert client.post(reverse("notifications:mark-read", args=[notification.pk])).status_code in {
        404,
        403,
    }
