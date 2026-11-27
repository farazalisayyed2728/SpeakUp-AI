from django.conf import settings
from django.db import models


class UserProfile(models.Model):
    DAILY_GOAL_CHOICES = [(minutes, f"{minutes} minutes") for minutes in (5, 10, 15, 20, 30)]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    # IANA name, e.g. "Asia/Kolkata". Phase 6 uses it for timezone-aware streaks.
    timezone = models.CharField(max_length=64, default="UTC")
    practice_focus = models.CharField(max_length=250, blank=True)
    daily_goal_minutes = models.PositiveSmallIntegerField(default=10, choices=DAILY_GOAL_CHOICES)
    reduce_motion = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Profile<{self.user_id}>"
