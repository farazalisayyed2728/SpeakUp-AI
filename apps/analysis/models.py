from django.conf import settings
from django.db import models


class AIConsent(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai_consent"
    )
    provider = models.CharField(max_length=40, default="fake")
    wording_version = models.CharField(max_length=20)
    consented = models.BooleanField(default=False)
    agreed_at = models.DateTimeField(auto_now_add=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user_id}: {self.provider}"

    @property
    def active(self):
        return self.consented and self.withdrawn_at is None


class AnalysisJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        NORMALISING = "normalising", "Preparing audio"
        TRANSCRIBING = "transcribing", "Transcribing"
        ANALYSING = "analysing", "Analysing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="analysis_jobs"
    )
    session = models.ForeignKey(
        "practice_sessions.PracticeSession",
        on_delete=models.CASCADE,
        related_name="analysis_jobs",
    )
    recording = models.ForeignKey(
        "recordings.SessionArtifact",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="analysis_jobs",
    )
    input_type = models.CharField(
        max_length=10,
        choices=[("typed", "Typed"), ("audio", "Audio")],
        default="audio",
    )
    source_text = models.TextField(blank=True, max_length=20000)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    stage = models.CharField(max_length=40, blank=True)
    idempotency_key = models.CharField(max_length=120, unique=True)
    analysis_version = models.CharField(max_length=20, default="v1")
    provider = models.CharField(max_length=40, default="fake")
    model = models.CharField(max_length=80, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=40, blank=True)
    error_message = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="analysis_job_user_created"),
            models.Index(fields=["status", "-updated_at"], name="analysis_job_status_update"),
        ]

    def __str__(self):
        return f"AnalysisJob<{self.pk}> {self.status}"


class Transcript(models.Model):
    job = models.OneToOneField(AnalysisJob, on_delete=models.CASCADE, related_name="transcript")
    text = models.TextField()
    segments = models.JSONField(default=list, blank=True)
    language = models.CharField(max_length=20, default="en")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Transcript<{self.pk}>"


class AnalysisResult(models.Model):
    job = models.OneToOneField(AnalysisJob, on_delete=models.CASCADE, related_name="result")
    feedback = models.JSONField(default=dict)
    measured_metrics = models.JSONField(default=dict)
    limitations = models.JSONField(default=list)
    provider = models.CharField(max_length=40)
    model = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"AnalysisResult<{self.pk}>"


class AIUsageRecord(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    job = models.ForeignKey(
        AnalysisJob,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="usage_records",
    )
    provider = models.CharField(max_length=40)
    model = models.CharField(max_length=80)
    status = models.CharField(max_length=20)
    latency_ms = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_microdollars = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.provider}: {self.status}"


class AIProviderConfig(models.Model):
    provider = models.CharField(max_length=40)
    model = models.CharField(max_length=80)
    enabled = models.BooleanField(default=False)
    pricing = models.JSONField(default=dict, blank=True)
    limits = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "model"], name="ai_provider_model_unique")
        ]

    def __str__(self):
        return f"{self.provider}/{self.model}"
