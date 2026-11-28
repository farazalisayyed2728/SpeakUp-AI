from datetime import UTC, datetime, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession
from apps.practice_sessions.services import (
    abandon_stale_sessions,
    autosave_answer,
    create_session,
    delete_session,
    transition_session,
)
from apps.practice_sessions.tasks import abandon_stale_practice_sessions

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalog():
    mode = PracticeMode.objects.create(
        slug="test-job-interview",
        name="Test job interview",
        blurb="Interview practice.",
    )
    prompt = PracticePrompt.objects.create(
        mode=mode,
        text="Tell me about a project.",
        difficulty=PracticePrompt.Difficulty.MEDIUM,
    )
    return mode, prompt


def test_session_transitions_accumulate_only_active_time(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    start = datetime(2026, 1, 1, tzinfo=UTC)
    session, created = create_session(
        user=user, mode=mode, prompt=prompt, style="typed", duration_minutes=2, now=start
    )

    assert created is True
    transition_session(user=user, session_id=session.pk, action="start", now=start)
    transition_session(
        user=user,
        session_id=session.pk,
        action="pause",
        now=start + timedelta(seconds=40),
    )
    transition_session(
        user=user,
        session_id=session.pk,
        action="resume",
        now=start + timedelta(seconds=90),
    )
    completed = transition_session(
        user=user,
        session_id=session.pk,
        action="finish",
        now=start + timedelta(seconds=120),
        rating=4,
        note="Good structure.",
    )

    assert completed.status == PracticeSession.Status.COMPLETED
    assert completed.active_seconds == 70
    assert completed.self_rating == 4
    assert completed.self_note == "Good structure."


def test_duplicate_start_and_finish_are_idempotent(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    start = datetime(2026, 1, 1, tzinfo=UTC)
    session, _ = create_session(
        user=user, mode=mode, prompt=prompt, style="speak_aloud", duration_minutes=1, now=start
    )

    first, created = create_session(
        user=user, mode=mode, prompt=prompt, style="typed", duration_minutes=5, now=start
    )
    assert created is False
    assert first.pk == session.pk

    transition_session(user=user, session_id=session.pk, action="start", now=start)
    transition_session(
        user=user,
        session_id=session.pk,
        action="start",
        now=start + timedelta(seconds=10),
    )
    completed = transition_session(
        user=user,
        session_id=session.pk,
        action="finish",
        now=start + timedelta(seconds=30),
    )
    repeated = transition_session(
        user=user,
        session_id=session.pk,
        action="finish",
        now=start + timedelta(seconds=60),
        rating=1,
        note="Must not replace the first finish.",
    )

    assert completed.active_seconds == repeated.active_seconds == 30
    assert repeated.self_rating is None


def test_database_rejects_a_second_active_session(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style="typed",
        duration_minutes=2,
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        PracticeSession.objects.create(
            user=user,
            mode=mode,
            prompt=prompt,
            mode_name=mode.name,
            mode_slug=mode.slug,
            prompt_text=prompt.text,
            difficulty=prompt.difficulty,
            style=PracticeSession.Style.TYPED,
            duration_minutes=2,
        )


def test_invalid_transition_does_not_change_session(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    session, _ = create_session(
        user=user, mode=mode, prompt=prompt, style="typed", duration_minutes=2
    )

    with pytest.raises(ValidationError, match="cannot be paused"):
        transition_session(user=user, session_id=session.pk, action="pause")

    session.refresh_from_db()
    assert session.status == PracticeSession.Status.DRAFT


def test_autosave_is_owner_scoped_and_only_accepts_typed_sessions(make_user, catalog):
    user = make_user()
    other_user = make_user(email="other@example.com")
    mode, prompt = catalog
    session, _ = create_session(
        user=user, mode=mode, prompt=prompt, style="typed", duration_minutes=2
    )
    transition_session(user=user, session_id=session.pk, action="start")

    saved = autosave_answer(user=user, session_id=session.pk, answer="My answer.")
    assert saved.answer_text == "My answer."
    with pytest.raises(PracticeSession.DoesNotExist):
        autosave_answer(user=other_user, session_id=session.pk, answer="Intrusion.")


def test_speak_aloud_does_not_accept_a_typed_answer(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    session, _ = create_session(
        user=user, mode=mode, prompt=prompt, style="speak_aloud", duration_minutes=1
    )
    transition_session(user=user, session_id=session.pk, action="start")

    with pytest.raises(ValidationError, match="Only typed answers"):
        autosave_answer(user=user, session_id=session.pk, answer="Not recorded.")


def test_cleanup_abandons_stale_session_without_overcounting(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    start = datetime(2026, 1, 1, tzinfo=UTC)
    session, _ = create_session(
        user=user, mode=mode, prompt=prompt, style="speak_aloud", duration_minutes=1, now=start
    )
    transition_session(user=user, session_id=session.pk, action="start", now=start)

    count = abandon_stale_sessions(now=start + timedelta(hours=25))

    session.refresh_from_db()
    assert count == 1
    assert session.status == PracticeSession.Status.ABANDONED
    assert session.active_seconds == 60
    assert abandon_stale_sessions(now=start + timedelta(hours=26)) == 0


def test_scheduled_cleanup_task_abandons_stale_sessions(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    stale_since = timezone.now() - timedelta(hours=25)
    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style="typed",
        duration_minutes=2,
        now=stale_since,
    )
    transition_session(
        user=user, session_id=session.pk, action="start", now=stale_since
    )

    assert abandon_stale_practice_sessions.run() == 1
    session.refresh_from_db()
    assert session.status == PracticeSession.Status.ABANDONED


def test_delete_is_soft_and_idempotent(make_user, catalog):
    user = make_user()
    mode, prompt = catalog
    session, _ = create_session(
        user=user, mode=mode, prompt=prompt, style="typed", duration_minutes=2
    )

    deleted = delete_session(user=user, session_id=session.pk)
    again = delete_session(user=user, session_id=session.pk)

    assert deleted.status == PracticeSession.Status.DELETED
    assert again.deleted_at == deleted.deleted_at
    assert PracticeSession.objects.filter(pk=session.pk).exists()
