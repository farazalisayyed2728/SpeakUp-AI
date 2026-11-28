from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class PracticeSession(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In progress"
        PAUSED = "paused", "Paused"
        COMPLETED = "completed", "Completed"
        ABANDONED = "abandoned", "Abandoned"
        DELETED = "deleted", "Deleted"

    class Style(models.TextChoices):
        TYPED = "typed", "Type your answer"
        SPEAK_ALOUD = "speak_aloud", "Speak aloud (not recorded)"

    class Duration(models.IntegerChoices):
        ONE_MINUTE = 1, "1 minute"
        TWO_MINUTES = 2, "2 minutes"
        THREE_MINUTES = 3, "3 minutes"
        FIVE_MINUTES = 5, "5 minutes"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="practice_sessions"
    )
    mode = models.ForeignKey(
        "practice.PracticeMode",
        null=True,
        on_delete=models.SET_NULL,
        related_name="sessions",
    )
    prompt = models.ForeignKey(
        "practice.PracticePrompt",
        null=True,
        on_delete=models.SET_NULL,
        related_name="sessions",
    )
    mode_name = models.CharField(max_length=100)
    mode_slug = models.SlugField(max_length=80)
    prompt_text = models.CharField(max_length=500)
    difficulty = models.CharField(
        max_length=10,
        choices=[
            ("easy", "Easy"),
            ("medium", "Medium"),
            ("hard", "Hard"),
        ],
    )
    style = models.CharField(max_length=16, choices=Style.choices)
    duration_minutes = models.PositiveSmallIntegerField(choices=Duration.choices, default=2)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    answer_text = models.TextField(blank=True, max_length=20000)
    self_rating = models.PositiveSmallIntegerField(null=True, blank=True)
    self_note = models.CharField(max_length=1000, blank=True)
    active_seconds = models.PositiveIntegerField(default=0)
    segment_started_at = models.DateTimeField(null=True, blank=True)
    last_activity_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="practice_sess_user_created"),
            models.Index(fields=["status", "last_activity_at"], name="practice_sess_cleanup"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status__in=["draft", "in_progress", "paused"]),
                name="practice_one_active_per_user",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "draft",
                        "in_progress",
                        "paused",
                        "completed",
                        "abandoned",
                        "deleted",
                    ]
                ),
                name="practice_session_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(duration_minutes__in=[1, 2, 3, 5]),
                name="practice_session_duration_valid",
            ),
            models.CheckConstraint(
                condition=Q(style__in=["typed", "speak_aloud"]),
                name="practice_session_style_valid",
            ),
            models.CheckConstraint(
                condition=Q(difficulty__in=["easy", "medium", "hard"]),
                name="practice_session_difficulty_valid",
            ),
            models.CheckConstraint(
                condition=Q(self_rating__isnull=True) | Q(self_rating__gte=1, self_rating__lte=5),
                name="practice_session_rating_valid",
            ),
            models.CheckConstraint(
                condition=Q(status="in_progress", segment_started_at__isnull=False)
                | (~Q(status="in_progress") & Q(segment_started_at__isnull=True)),
                name="practice_session_segment_state",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["completed", "abandoned"], closed_at__isnull=False)
                | (~Q(status__in=["completed", "abandoned"]) & Q(closed_at__isnull=True)),
                name="practice_session_closed_state",
            ),
            models.CheckConstraint(
                condition=Q(status="deleted", deleted_at__isnull=False)
                | (~Q(status="deleted") & Q(deleted_at__isnull=True)),
                name="practice_session_deleted_state",
            ),
        ]

    def __str__(self):
        return f"{self.mode_name} - {self.created_at:%Y-%m-%d}"
