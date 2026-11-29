from django.conf import settings
from django.db import models


class DailyActivity(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="daily_activity"
    )
    local_date = models.DateField()
    sessions_completed = models.PositiveIntegerField(default=0)
    active_seconds = models.PositiveIntegerField(default=0)
    xp_earned = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-local_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "local_date"], name="analytics_one_activity_per_user_day"
            )
        ]
        indexes = [models.Index(fields=["user", "-local_date"], name="analytics_user_date_idx")]

    def __str__(self):
        return f"{self.user_id} {self.local_date}"
