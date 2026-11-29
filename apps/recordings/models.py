from django.conf import settings
from django.db import models
from django.utils import timezone


class ConsentRecord(models.Model):
    class Purpose(models.TextChoices):
        MICROPHONE = "microphone", "Microphone recording"
        CAMERA = "camera", "Camera preview"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consents"
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    wording_version = models.CharField(max_length=20)
    agreed_at = models.DateTimeField(auto_now_add=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "purpose"], name="recordings_one_consent_per_purpose"
            )
        ]

    @property
    def active(self):
        return self.withdrawn_at is None

    def __str__(self):
        return f"{self.user_id}: {self.purpose}"


class SessionArtifact(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        UPLOADING = "uploading", "Uploading"
        VALIDATING = "validating", "Validating"
        STORED = "stored", "Stored"
        FAILED = "failed", "Failed"
        DELETED = "deleted", "Deleted"
        EXPIRED = "expired", "Expired"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recordings"
    )
    session = models.ForeignKey(
        "practice_sessions.PracticeSession",
        on_delete=models.CASCADE,
        related_name="recordings",
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    object_key = models.CharField(max_length=300, blank=True)
    detected_type = models.CharField(max_length=100, blank=True)
    checksum = models.CharField(max_length=64, blank=True)
    size_bytes = models.PositiveBigIntegerField(default=0)
    claimed_duration_seconds = models.PositiveIntegerField(default=0)
    actual_duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deletion_retry_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="recording_user_created_idx"),
            models.Index(fields=["status", "expires_at"], name="recording_status_expiry_idx"),
        ]

    def __str__(self):
        return f"Recording<{self.pk}> {self.status}"
