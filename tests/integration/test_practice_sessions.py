from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections, connection
from django.test import Client
from django.urls import reverse

from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession
from apps.practice_sessions.services import create_session, transition_session

pytestmark = pytest.mark.django_db


@pytest.fixture
def prompt():
    mode = PracticeMode.objects.get(slug="job-interview")
    return mode, PracticePrompt.objects.filter(mode=mode, is_active=True).first()


def test_user_can_complete_a_typed_session_and_review_measurements(make_user, prompt):
    user = make_user()
    mode, selected_prompt = prompt
    client = Client()
    client.force_login(user)

    setup_response = client.post(
        reverse("practice:setup", kwargs={"mode_slug": mode.slug}),
        {
            "difficulty": selected_prompt.difficulty,
            "prompt": selected_prompt.pk,
            "style": PracticeSession.Style.TYPED,
            "duration_minutes": 2,
        },
    )
    assert setup_response.status_code == 302
    session = PracticeSession.objects.get(user=user)

    client.post(
        reverse("practice:action", kwargs={"session_id": session.pk}),
        {"action": "start"},
    )
    save_response = client.post(
        reverse("practice:autosave", kwargs={"session_id": session.pk}),
        {"answer": "I planned the work, asked questions, and delivered it."},
    )
    finish_response = client.post(
        reverse("practice:action", kwargs={"session_id": session.pk}),
        {"action": "finish", "rating": "4", "note": "Clearer ending next time."},
    )

    session.refresh_from_db()
    assert save_response.status_code == 200
    assert save_response.json()["saved"] is True
    assert finish_response.status_code == 302
    assert session.status == PracticeSession.Status.COMPLETED
    assert session.answer_text.startswith("I planned")
    assert session.self_rating == 4
    assert session.self_note == "Clearer ending next time."

    detail = client.get(reverse("practice:detail", kwargs={"session_id": session.pk}))
    assert detail.status_code == 200
    assert b"9 words" in detail.content
    assert b"seconds" in detail.content


def test_speak_aloud_completion_requires_rating_and_never_renders_answer_input(make_user, prompt):
    user = make_user()
    mode, selected_prompt = prompt
    client = Client()
    client.force_login(user)
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=selected_prompt,
        style=PracticeSession.Style.SPEAK_ALOUD,
        duration_minutes=1,
    )
    client.post(
        reverse("practice:action", kwargs={"session_id": session.pk}),
        {"action": "start"},
    )

    room = client.get(reverse("practice:room", kwargs={"session_id": session.pk}))
    assert room.status_code == 200
    assert b"no audio or transcript is recorded" in room.content.lower()
    assert b"name=\"answer\"" not in room.content

    response = client.post(
        reverse("practice:action", kwargs={"session_id": session.pk}),
        {"action": "finish", "rating": "", "note": ""},
    )
    assert response.status_code == 302
    session.refresh_from_db()
    assert session.status == PracticeSession.Status.IN_PROGRESS


def test_session_views_hide_other_users_sessions(make_user, prompt):
    owner = make_user()
    other_user = make_user(email="other@example.com")
    mode, selected_prompt = prompt
    session, _ = create_session(
        user=owner,
        mode=mode,
        prompt=selected_prompt,
        style=PracticeSession.Style.TYPED,
        duration_minutes=2,
    )
    client = Client()
    client.force_login(other_user)

    for url in (
        reverse("practice:room", kwargs={"session_id": session.pk}),
        reverse("practice:detail", kwargs={"session_id": session.pk}),
    ):
        assert client.get(url).status_code == 404
    for url, data in (
        (reverse("practice:action", kwargs={"session_id": session.pk}), {"action": "start"}),
        (reverse("practice:autosave", kwargs={"session_id": session.pk}), {"answer": "No."}),
        (reverse("practice:delete", kwargs={"session_id": session.pk}), {}),
    ):
        assert client.post(url, data).status_code == 404


@pytest.mark.parametrize(
    "url_name,kwargs",
    [
        ("practice:modes", {}),
        ("practice:history", {}),
        ("practice:setup", {"mode_slug": "job-interview"}),
        ("practice:room", {"session_id": 1}),
        ("practice:detail", {"session_id": 1}),
    ],
)
def test_practice_pages_require_login(client, url_name, kwargs):
    response = client.get(reverse(url_name, kwargs=kwargs))
    assert response.status_code == 302
    assert response.url.startswith("/accounts/login/")


def test_setup_enforces_csrf_for_signed_in_users(make_user):
    user = make_user()
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)

    response = client.post(
        reverse("practice:setup", kwargs={"mode_slug": "job-interview"}),
        {
            "difficulty": "medium",
            "prompt": "",
            "style": "typed",
            "duration_minutes": "2",
        },
    )

    assert response.status_code == 403


def test_starting_more_than_ten_sessions_per_hour_is_rate_limited(make_user, prompt):
    user = make_user()
    mode, selected_prompt = prompt
    client = Client()
    client.force_login(user)
    setup_url = reverse("practice:setup", kwargs={"mode_slug": mode.slug})

    for _ in range(10):
        response = client.post(
            setup_url,
            {
                "difficulty": selected_prompt.difficulty,
                "prompt": selected_prompt.pk,
                "style": PracticeSession.Style.TYPED,
                "duration_minutes": 1,
            },
        )
        assert response.status_code == 302
        session = PracticeSession.objects.get(
            user=user,
            status=PracticeSession.Status.DRAFT,
        )
        client.post(
            reverse("practice:action", kwargs={"session_id": session.pk}),
            {"action": "start"},
        )
        client.post(
            reverse("practice:action", kwargs={"session_id": session.pk}),
            {"action": "finish"},
        )

    limited = client.post(
        setup_url,
        {
            "difficulty": selected_prompt.difficulty,
            "prompt": selected_prompt.pk,
            "style": PracticeSession.Style.TYPED,
            "duration_minutes": 1,
        },
    )

    assert limited.status_code == 429
    assert PracticeSession.objects.filter(user=user).count() == 10


@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="Concurrent row-lock behavior is verified on PostgreSQL.",
)
@pytest.mark.django_db(transaction=True)
def test_concurrent_finish_requests_complete_once(make_user, prompt):
    user = make_user()
    mode, selected_prompt = prompt
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=selected_prompt,
        style=PracticeSession.Style.TYPED,
        duration_minutes=2,
    )
    transition_session(user=user, session_id=session.pk, action="start")
    barrier = Barrier(2)

    def finish():
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            return transition_session(user=user, session_id=session.pk, action="finish")
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _index: finish(), range(2)))

    session.refresh_from_db()
    assert all(result.status == PracticeSession.Status.COMPLETED for result in results)
    assert session.status == PracticeSession.Status.COMPLETED
    assert session.active_seconds >= 0
