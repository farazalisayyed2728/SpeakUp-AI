from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.practice.models import PracticeMode, PracticePrompt

from .models import PracticeSession

ACTIVE_STATUSES = [
    PracticeSession.Status.DRAFT,
    PracticeSession.Status.IN_PROGRESS,
    PracticeSession.Status.PAUSED,
]
SESSION_TIMEOUT = timedelta(hours=24)


def create_session(
    *,
    user,
    mode: PracticeMode,
    prompt: PracticePrompt,
    style: str,
    duration_minutes: int,
    now=None,
) -> tuple[PracticeSession, bool]:
    now = now or timezone.now()
    if not mode.pk or not mode.is_active or not prompt.pk or not prompt.is_active:
        raise ValidationError("Choose an available practice mode and prompt.")
    if prompt.mode_id != mode.pk:
        raise ValidationError("The selected prompt does not belong to this mode.")
    if style not in PracticeSession.Style.values:
        raise ValidationError("Choose a valid practice style.")
    if duration_minutes not in PracticeSession.Duration.values:
        raise ValidationError("Choose a valid practice duration.")

    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        existing = (
            PracticeSession.objects.filter(user=user, status__in=ACTIVE_STATUSES)
            .order_by("-created_at", "-pk")
            .first()
        )
        if existing:
            return existing, False
        try:
            with transaction.atomic():
                session = PracticeSession.objects.create(
                    user=user,
                    mode=mode,
                    prompt=prompt,
                    mode_name=mode.name,
                    mode_slug=mode.slug,
                    prompt_text=prompt.text,
                    difficulty=prompt.difficulty,
                    style=style,
                    duration_minutes=duration_minutes,
                    last_activity_at=now,
                )
        except IntegrityError:
            existing = (
                PracticeSession.objects.filter(user=user, status__in=ACTIVE_STATUSES)
                .order_by("-created_at", "-pk")
                .first()
            )
            if existing is None:
                raise
            return existing, False
    return session, True


def transition_session(*, user, session_id: int, action: str, now=None, rating=None, note=""):
    now = now or timezone.now()
    with transaction.atomic():
        session = PracticeSession.objects.select_for_update().get(pk=session_id, user=user)
        status = session.status

        if action == "start" and status == PracticeSession.Status.IN_PROGRESS:
            return session
        if action == "pause" and status == PracticeSession.Status.PAUSED:
            return session
        if action == "resume" and status == PracticeSession.Status.IN_PROGRESS:
            return session
        if action == "finish" and status == PracticeSession.Status.COMPLETED:
            return session

        if action == "start" and status == PracticeSession.Status.DRAFT:
            session.status = PracticeSession.Status.IN_PROGRESS
            session.segment_started_at = now
        elif action == "pause" and status == PracticeSession.Status.IN_PROGRESS:
            session.active_seconds += _current_segment_seconds(session, now)
            session.status = PracticeSession.Status.PAUSED
            session.segment_started_at = None
        elif action == "resume" and status == PracticeSession.Status.PAUSED:
            session.status = PracticeSession.Status.IN_PROGRESS
            session.segment_started_at = now
        elif action == "finish" and status in {
            PracticeSession.Status.IN_PROGRESS,
            PracticeSession.Status.PAUSED,
        }:
            if status == PracticeSession.Status.IN_PROGRESS:
                session.active_seconds += _current_segment_seconds(session, now)
            if rating is not None and not 1 <= rating <= 5:
                raise ValidationError("Choose a rating from 1 to 5.")
            if len(note) > 1000:
                raise ValidationError("Your note must be 1,000 characters or fewer.")
            session.status = PracticeSession.Status.COMPLETED
            session.segment_started_at = None
            session.closed_at = now
            session.self_rating = rating
            session.self_note = note
        else:
            action_verbs = {
                "start": "started",
                "pause": "paused",
                "resume": "resumed",
                "finish": "finished",
            }
            verb = action_verbs.get(action, "changed")
            raise ValidationError(f"This session cannot be {verb} from its current state.")

        session.last_activity_at = now
        session.save(
            update_fields=[
                "status",
                "active_seconds",
                "segment_started_at",
                "closed_at",
                "self_rating",
                "self_note",
                "last_activity_at",
                "updated_at",
            ]
        )
        if action == "finish" and session.status == PracticeSession.Status.COMPLETED:
            from apps.gamification.services import award_completed_session

            award_completed_session(user=user, session=session)
        return session


def autosave_answer(*, user, session_id: int, answer: str):
    if len(answer) > 20000:
        raise ValidationError("Your answer must be 20,000 characters or fewer.")
    with transaction.atomic():
        session = PracticeSession.objects.select_for_update().get(pk=session_id, user=user)
        if session.style != PracticeSession.Style.TYPED:
            raise ValidationError("Only typed answers can be saved.")
        if session.status not in {
            PracticeSession.Status.IN_PROGRESS,
            PracticeSession.Status.PAUSED,
        }:
            raise ValidationError("Start the session before saving an answer.")
        if session.answer_text != answer:
            session.answer_text = answer
            session.last_activity_at = timezone.now()
            session.save(update_fields=["answer_text", "last_activity_at", "updated_at"])
        return session


def delete_session(*, user, session_id: int, now=None):
    now = now or timezone.now()
    with transaction.atomic():
        session = PracticeSession.objects.select_for_update().get(pk=session_id, user=user)
        if session.status == PracticeSession.Status.DELETED:
            return session
        session.status = PracticeSession.Status.DELETED
        session.segment_started_at = None
        session.closed_at = None
        session.deleted_at = now
        session.last_activity_at = now
        session.save(
            update_fields=[
                "status",
                "segment_started_at",
                "closed_at",
                "deleted_at",
                "last_activity_at",
                "updated_at",
            ]
        )
        return session


def abandon_stale_sessions(*, now=None, timeout=SESSION_TIMEOUT) -> int:
    now = now or timezone.now()
    cutoff = now - timeout
    count = 0
    with transaction.atomic():
        sessions = PracticeSession.objects.select_for_update().filter(
            status__in=ACTIVE_STATUSES,
            last_activity_at__lte=cutoff,
        )
        for session in sessions:
            if session.status == PracticeSession.Status.IN_PROGRESS:
                elapsed = _current_segment_seconds(session, now)
                remaining = max(0, session.duration_minutes * 60 - session.active_seconds)
                session.active_seconds += min(elapsed, remaining)
                session.segment_started_at = None
            session.status = PracticeSession.Status.ABANDONED
            session.closed_at = now
            session.last_activity_at = now
            session.save(
                update_fields=[
                    "status",
                    "active_seconds",
                    "segment_started_at",
                    "closed_at",
                    "last_activity_at",
                    "updated_at",
                ]
            )
            count += 1
    return count


def _current_segment_seconds(session: PracticeSession, now) -> int:
    if session.segment_started_at is None:
        raise ValidationError("The session timer is not running.")
    return max(0, int((now - session.segment_started_at).total_seconds()))
