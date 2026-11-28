import pytest
from django.contrib import admin
from django.test import Client
from django.urls import reverse

from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession
from apps.practice_sessions.services import create_session

pytestmark = pytest.mark.django_db


def test_session_mutations_require_csrf(make_user):
    user = make_user()
    mode = PracticeMode.objects.get(slug="job-interview")
    prompt = PracticePrompt.objects.filter(mode=mode, is_active=True).first()
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.TYPED,
        duration_minutes=2,
    )
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    client.get(reverse("practice:room", kwargs={"session_id": session.pk}))

    requests = (
        (reverse("practice:action", kwargs={"session_id": session.pk}), {"action": "start"}),
        (reverse("practice:autosave", kwargs={"session_id": session.pk}), {"answer": "Text"}),
        (reverse("practice:delete", kwargs={"session_id": session.pk}), {}),
    )
    for url, data in requests:
        assert client.post(url, data).status_code == 403


def test_private_sessions_are_not_registered_in_staff_admin(make_user):
    staff_user = make_user(
        email="staff@example.com",
        is_staff=True,
        is_superuser=True,
    )
    client = Client()
    client.force_login(staff_user)

    assert PracticeSession not in admin.site._registry
    response = client.get("/admin/practice_sessions/practicesession/")
    assert response.status_code == 404


def test_rate_limit_is_user_scoped(make_user):
    user_a = make_user()
    user_b = make_user(email="other@example.com")
    from apps.core.ratelimit import hit
    from apps.practice_sessions.ratelimits import START_SESSION_USER

    for _ in range(START_SESSION_USER.limit):
        assert hit(START_SESSION_USER, str(user_a.pk)).allowed
    assert not hit(START_SESSION_USER, str(user_a.pk)).allowed
    assert hit(START_SESSION_USER, str(user_b.pk)).allowed
