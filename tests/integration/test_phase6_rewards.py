import pytest

from apps.analytics.models import DailyActivity
from apps.gamification.models import UserProgress, XPTransaction
from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession
from apps.practice_sessions.services import transition_session


def make_setup():
    mode = PracticeMode.objects.create(
        slug="interview", name="Interview", blurb="Practice interviews"
    )
    prompt = PracticePrompt.objects.create(
        mode=mode, text="Tell me about yourself.", difficulty="easy"
    )
    return mode, prompt


@pytest.mark.django_db
def test_finishing_session_awards_one_reward(make_user):
    user = make_user(verified=True)
    mode, prompt = make_setup()
    from apps.practice_sessions.services import create_session

    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.SPEAK_ALOUD,
        duration_minutes=1,
    )
    session.segment_started_at = session.created_at
    session.status = PracticeSession.Status.IN_PROGRESS
    session.active_seconds = 60
    session.save(update_fields=["segment_started_at", "status", "active_seconds"])

    completed = transition_session(
        user=user, session_id=session.pk, action="finish", rating=4, note="Good"
    )
    assert completed.status == PracticeSession.Status.COMPLETED
    assert XPTransaction.objects.filter(user=user, source=f"session:{session.pk}").count() == 1
    assert UserProgress.objects.get(user=user).total_xp >= 1
    assert DailyActivity.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_duplicate_finish_does_not_duplicate_reward(make_user):
    user = make_user(verified=True)
    mode, prompt = make_setup()
    from apps.practice_sessions.services import create_session

    session, _ = create_session(
        user=user,
        mode=mode,
        prompt=prompt,
        style=PracticeSession.Style.SPEAK_ALOUD,
        duration_minutes=1,
    )
    session.status = PracticeSession.Status.IN_PROGRESS
    session.segment_started_at = session.created_at
    session.active_seconds = 60
    session.save(update_fields=["status", "segment_started_at", "active_seconds"])
    transition_session(user=user, session_id=session.pk, action="finish")
    transition_session(user=user, session_id=session.pk, action="finish")
    assert XPTransaction.objects.filter(user=user, source=f"session:{session.pk}").count() == 1
