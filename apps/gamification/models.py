from django.conf import settings
from django.db import models
from django.db.models import Q

LEVELS = (
    (0, "Beginner"),
    (100, "Explorer"),
    (400, "Confident Speaker"),
    (1000, "Skilled Speaker"),
    (2500, "Communication Master"),
)


class XPTransaction(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="xp_transactions"
    )
    amount = models.IntegerField()
    reason = models.CharField(max_length=100)
    source = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "source", "reason"], name="gamification_unique_reward"
            ),
            models.CheckConstraint(condition=~Q(amount=0), name="gamification_xp_nonzero"),
        ]
        indexes = [models.Index(fields=["user", "-created_at"], name="gamification_xp_user_idx")]

    def __str__(self):
        return f"{self.user_id}: {self.amount:+d} XP"


class UserProgress(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="progress"
    )
    total_xp = models.PositiveIntegerField(default=0)
    level = models.PositiveSmallIntegerField(default=0)
    highest_level = models.PositiveSmallIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user_id}: {self.total_xp} XP"


class UserStreak(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="streak"
    )
    current_days = models.PositiveIntegerField(default=0)
    longest_days = models.PositiveIntegerField(default=0)
    last_goal_date = models.DateField(null=True, blank=True)
    grace_week_start = models.DateField(null=True, blank=True)
    grace_used = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user_id}: {self.current_days} days"


class Achievement(models.Model):
    class Tier(models.TextChoices):
        BRONZE = "bronze", "Bronze"
        SILVER = "silver", "Silver"
        GOLD = "gold", "Gold"

    code = models.CharField(max_length=50)
    title = models.CharField(max_length=100)
    description = models.CharField(max_length=300)
    tier = models.CharField(max_length=10, choices=Tier.choices)
    rule_type = models.CharField(max_length=30)
    rule_value = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["code", "tier"], name="gamification_unique_achievement_tier"
            )
        ]

    def __str__(self):
        return f"{self.title} ({self.tier})"


class UserAchievement(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="achievements"
    )
    achievement = models.ForeignKey(Achievement, on_delete=models.CASCADE)
    earned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "achievement"], name="gamification_unique_user_achievement"
            )
        ]

    def __str__(self):
        return f"{self.user_id}: {self.achievement_id}"


class Challenge(models.Model):
    code = models.CharField(max_length=50, unique=True)
    title = models.CharField(max_length=100)
    description = models.CharField(max_length=300)
    xp_reward = models.PositiveIntegerField(default=25)

    def __str__(self):
        return self.title


class UserChallenge(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="challenges"
    )
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE)
    local_day = models.DateField()
    completed_at = models.DateTimeField(null=True, blank=True)
    reward_granted = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "challenge", "local_day"],
                name="gamification_one_challenge_per_day",
            )
        ]

    def __str__(self):
        return f"{self.user_id}: {self.challenge_id} {self.local_day}"
