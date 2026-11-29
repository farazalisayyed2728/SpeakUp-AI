from celery import shared_task
from django.utils import timezone

from .models import SessionArtifact
from .storage import memory_storage


@shared_task(name="recordings.validate_recordings", queue="heavy")
def validate_recordings() -> int:
    count = 0
    for artifact in SessionArtifact.objects.filter(status=SessionArtifact.Status.VALIDATING):
        # The memory backend is validated in the upload request; S3 backends add ffprobe in this task.
        if memory_storage.exists(artifact.object_key):
            artifact.status = SessionArtifact.Status.STORED
            artifact.save(update_fields=["status", "updated_at"])
            count += 1
    return count


@shared_task(name="recordings.expire_recordings", queue="heavy")
def expire_recordings() -> int:
    count = 0
    for artifact in SessionArtifact.objects.filter(
        status__in=[
            SessionArtifact.Status.STORED,
            SessionArtifact.Status.FAILED,
            SessionArtifact.Status.VALIDATING,
        ],
        expires_at__lte=timezone.now(),
    ):
        memory_storage.delete(artifact.object_key)
        artifact.status = SessionArtifact.Status.EXPIRED
        artifact.deleted_at = timezone.now()
        artifact.save(update_fields=["status", "deleted_at", "updated_at"])
        count += 1
    return count


@shared_task(name="recordings.retry_deletions", queue="heavy")
def retry_deletions() -> int:
    count = 0
    for artifact in SessionArtifact.objects.filter(
        status=SessionArtifact.Status.DELETED,
        deletion_retry_at__isnull=False,
        deletion_retry_at__lte=timezone.now(),
    ):
        memory_storage.delete(artifact.object_key)
        if not memory_storage.exists(artifact.object_key):
            artifact.deletion_retry_at = None
            artifact.save(update_fields=["deletion_retry_at", "updated_at"])
            count += 1
    return count
