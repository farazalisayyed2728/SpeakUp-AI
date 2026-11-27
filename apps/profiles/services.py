from django.db import transaction

from .models import UserProfile


@transaction.atomic
def update_profile(*, user, full_name: str, timezone: str, practice_focus: str) -> None:
    profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user)
    user.full_name = full_name
    user.save(update_fields=["full_name"])
    profile.timezone = timezone
    profile.practice_focus = practice_focus
    profile.save(update_fields=["timezone", "practice_focus", "updated_at"])


@transaction.atomic
def update_settings(*, user, daily_goal_minutes: int, reduce_motion: bool) -> None:
    profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user)
    profile.daily_goal_minutes = daily_goal_minutes
    profile.reduce_motion = reduce_motion
    profile.save(update_fields=["daily_goal_minutes", "reduce_motion", "updated_at"])


@transaction.atomic
def reset_settings(*, user) -> None:
    profile, _ = UserProfile.objects.select_for_update().get_or_create(user=user)
    profile.daily_goal_minutes = 10
    profile.reduce_motion = False
    profile.save(update_fields=["daily_goal_minutes", "reduce_motion", "updated_at"])
