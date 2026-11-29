from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import Sum

from apps.analytics.models import DailyActivity
from apps.notifications.models import Notification
from apps.practice_sessions.models import PracticeSession

from .models import (
    LEVELS,
    Achievement,
    UserAchievement,
    UserProgress,
    UserStreak,
    XPTransaction,
)

DAILY_XP_CAP = 200


def level_for_xp(total_xp: int) -> int:
    level = 0
    for index, (threshold, _name) in enumerate(LEVELS):
        if total_xp >= threshold:
            level = index
    return level


def award_completed_session(*, user, session: PracticeSession) -> int:
    if session.status != PracticeSession.Status.COMPLETED:
        return 0
    if session.closed_at is None:
        return 0

    profile = getattr(user, "profile", None)
    zone = ZoneInfo(profile.timezone) if profile and profile.timezone else ZoneInfo("UTC")
    local_date = session.closed_at.astimezone(zone).date()
    activity, _ = DailyActivity.objects.select_for_update().get_or_create(
        user=user, local_date=local_date
    )
    activity.sessions_completed += 1
    activity.active_seconds += session.active_seconds
    activity.save(update_fields=["sessions_completed", "active_seconds"])

    minimum_seconds = 30
    typed_qualifies = (
        session.style == PracticeSession.Style.TYPED and len(session.answer_text.split()) >= 10
    )
    if session.active_seconds < minimum_seconds or (
        session.style == PracticeSession.Style.TYPED and not typed_qualifies
    ):
        return _update_streak(user, session, local_date)

    daily_before = (
        DailyActivity.objects.filter(user=user, local_date=local_date).aggregate(
            xp=Sum("xp_earned")
        )["xp"]
        or 0
    )
    available = max(0, DAILY_XP_CAP - daily_before)
    base_xp = max(1, session.active_seconds // 60)

    is_first_mode = not PracticeSession.objects.filter(
        user=user,
        status=PracticeSession.Status.COMPLETED,
        mode_slug=session.mode_slug,
        closed_at__lt=session.closed_at,
    ).exists()
    bonus = 25 if is_first_mode else 0
    if session.difficulty == "hard":
        bonus += 15
    amount = min(available, base_xp + bonus)
    if amount <= 0:
        return _update_streak(user, session, local_date)

    _, created = XPTransaction.objects.get_or_create(
        user=user,
        source=f"session:{session.pk}",
        reason="session_completion",
        defaults={"amount": amount},
    )
    if not created:
        return 0

    activity.xp_earned += amount
    activity.save(update_fields=["xp_earned"])
    progress, _ = UserProgress.objects.select_for_update().get_or_create(user=user)
    progress.total_xp = (
        XPTransaction.objects.filter(user=user).aggregate(total=Sum("amount"))["total"] or 0
    )
    old_level = progress.level
    progress.level = level_for_xp(progress.total_xp)
    progress.highest_level = max(progress.highest_level, progress.level)
    progress.save(update_fields=["total_xp", "level", "highest_level", "updated_at"])

    if progress.level > old_level:
        name = LEVELS[progress.level][1]
        Notification.objects.create(
            user=user,
            kind="level_up",
            title=f"Level up: {name}",
            body=f"You reached {name}. Your next step is shown on your dashboard.",
            link="/",
        )

    _update_streak(user, session, local_date)
    _check_achievements(user)
    return amount


def _update_streak(user, session: PracticeSession, local_date) -> int:
    profile = getattr(user, "profile", None)
    goal_seconds = (profile.daily_goal_minutes * 60) if profile else 600
    day_seconds = (
        DailyActivity.objects.filter(user=user, local_date=local_date).aggregate(
            total=Sum("active_seconds")
        )["total"]
        or 0
    )
    if day_seconds < goal_seconds:
        return 0

    streak, _ = UserStreak.objects.select_for_update().get_or_create(user=user)
    if streak.last_goal_date == local_date:
        return 0
    if streak.last_goal_date is None:
        streak.current_days = 1
    else:
        gap = (local_date - streak.last_goal_date).days
        if gap == 1:
            streak.current_days += 1
        elif gap == 2:
            week_start = local_date - timedelta(days=local_date.weekday())
            if streak.grace_week_start != week_start:
                streak.grace_week_start = week_start
                streak.grace_used = False
            if not streak.grace_used:
                streak.grace_used = True
                streak.current_days += 2
            else:
                streak.current_days = 1
        else:
            streak.current_days = 1
    streak.last_goal_date = local_date
    streak.longest_days = max(streak.longest_days, streak.current_days)
    streak.save(
        update_fields=[
            "current_days",
            "longest_days",
            "last_goal_date",
            "grace_week_start",
            "grace_used",
            "updated_at",
        ]
    )
    return 0


def _check_achievements(user):
    achievements = (
        ("sessions_1", "First step", "Completed one practice session", "bronze", "sessions", 1),
        (
            "sessions_10",
            "Getting consistent",
            "Completed ten practice sessions",
            "silver",
            "sessions",
            10,
        ),
        (
            "sessions_50",
            "Practice regular",
            "Completed fifty practice sessions",
            "gold",
            "sessions",
            50,
        ),
        (
            "minutes_10",
            "Ten minutes invested",
            "Practised for ten minutes",
            "bronze",
            "minutes",
            10,
        ),
        ("minutes_60", "One hour invested", "Practised for sixty minutes", "silver", "minutes", 60),
        ("minutes_300", "Five hours invested", "Practised for five hours", "gold", "minutes", 300),
    )
    for code, title, description, tier, rule_type, rule_value in achievements:
        achievement, _ = Achievement.objects.get_or_create(
            code=code,
            tier=tier,
            defaults={
                "title": title,
                "description": description,
                "rule_type": rule_type,
                "rule_value": rule_value,
            },
        )
        earned = False
        if rule_type == "sessions":
            earned = (
                PracticeSession.objects.filter(
                    user=user, status=PracticeSession.Status.COMPLETED
                ).count()
                >= rule_value
            )
        else:
            seconds = (
                DailyActivity.objects.filter(user=user).aggregate(total=Sum("active_seconds"))[
                    "total"
                ]
                or 0
            )
            earned = seconds >= rule_value * 60
        if earned:
            user_achievement, created = UserAchievement.objects.get_or_create(
                user=user, achievement=achievement
            )
            if created:
                Notification.objects.create(
                    user=user,
                    kind="achievement",
                    title=f"Achievement unlocked: {achievement.title}",
                    body=achievement.description,
                    link="/progress/achievements/",
                )
