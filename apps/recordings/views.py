import hashlib
import uuid
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from apps.practice_sessions.models import PracticeSession

from .models import ConsentRecord, SessionArtifact
from .storage import memory_storage

MAX_AUDIO_BYTES = 100 * 1024 * 1024
MAX_DURATION_SECONDS = 300
DEFAULT_RETENTION_DAYS = 7
CONSENT_VERSION = "2026-01"


@login_required
@require_http_methods(["GET", "POST"])
def consent_view(request):
    consent, _ = ConsentRecord.objects.get_or_create(
        user=request.user,
        purpose=ConsentRecord.Purpose.MICROPHONE,
        defaults={"wording_version": CONSENT_VERSION},
    )
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "agree":
            consent.withdrawn_at = None
            consent.wording_version = CONSENT_VERSION
            consent.save(update_fields=["withdrawn_at", "wording_version"])
        elif action == "withdraw":
            consent.withdrawn_at = timezone.now()
            consent.save(update_fields=["withdrawn_at"])
        return redirect("recordings:consent")
    camera, _ = ConsentRecord.objects.get_or_create(
        user=request.user,
        purpose=ConsentRecord.Purpose.CAMERA,
        defaults={"wording_version": CONSENT_VERSION},
    )
    return render(
        request,
        "recordings/consent.html",
        {"microphone": consent, "camera": camera, "consent_version": CONSENT_VERSION},
    )


@login_required
@require_POST
def start_recording_view(request, session_id):
    get_object_or_404(PracticeSession, pk=session_id, user=request.user)
    consent = ConsentRecord.objects.filter(
        user=request.user,
        purpose=ConsentRecord.Purpose.MICROPHONE,
        withdrawn_at__isnull=True,
    ).first()
    if consent is None:
        return JsonResponse({"error": "Microphone consent is required."}, status=403)
    return JsonResponse({"allowed": True})


@login_required
@require_POST
def upload_view(request, session_id):
    session = get_object_or_404(PracticeSession, pk=session_id, user=request.user)
    consent = ConsentRecord.objects.filter(
        user=request.user,
        purpose=ConsentRecord.Purpose.MICROPHONE,
        withdrawn_at__isnull=True,
    ).first()
    if consent is None:
        return JsonResponse({"error": "Microphone consent is required."}, status=403)

    upload = request.FILES.get("audio")
    if upload is None:
        return JsonResponse({"error": "No audio file was uploaded."}, status=400)
    content = upload.read(MAX_AUDIO_BYTES + 1)
    if len(content) > MAX_AUDIO_BYTES:
        return JsonResponse({"error": "The recording exceeds the 100 MB limit."}, status=400)
    if len(content) == 0:
        return JsonResponse({"error": "The recording is empty."}, status=400)

    claimed_duration = int(request.POST.get("duration", "0") or 0)
    if claimed_duration > MAX_DURATION_SECONDS:
        return JsonResponse({"error": "The recording exceeds five minutes."}, status=400)

    checksum = hashlib.sha256(content).hexdigest()
    existing = SessionArtifact.objects.filter(user=request.user, checksum=checksum).first()
    if existing is not None:
        return JsonResponse({"artifact_id": existing.pk, "status": existing.status})

    object_key = f"recordings/{request.user.pk}/{uuid.uuid4().hex}.audio"
    memory_storage.put(object_key, content, upload.content_type or "application/octet-stream")
    artifact = SessionArtifact.objects.create(
        user=request.user,
        session=session,
        status=SessionArtifact.Status.VALIDATING,
        object_key=object_key,
        checksum=checksum,
        size_bytes=len(content),
        claimed_duration_seconds=claimed_duration,
        expires_at=timezone.now() + timedelta(days=DEFAULT_RETENTION_DAYS),
    )
    return JsonResponse(
        {"artifact_id": artifact.pk, "status": artifact.status},
        status=202,
    )


@login_required
def play_view(request, artifact_id):
    artifact = get_object_or_404(SessionArtifact, pk=artifact_id, user=request.user)
    if artifact.status != SessionArtifact.Status.STORED:
        raise Http404
    if not memory_storage.exists(artifact.object_key):
        raise Http404
    url = memory_storage.signed_url(artifact.object_key)
    return JsonResponse({"url": url})


@login_required
@require_POST
def delete_view(request, artifact_id):
    artifact = get_object_or_404(SessionArtifact, pk=artifact_id, user=request.user)
    from apps.analysis.services import purge_recording_derived_data

    purge_recording_derived_data(artifact)
    memory_storage.delete(artifact.object_key)
    artifact.status = SessionArtifact.Status.DELETED
    artifact.deleted_at = timezone.now()
    artifact.save(update_fields=["status", "deleted_at", "updated_at"])
    return redirect("recordings:consent")


@login_required
@require_POST
def delete_all_view(request):
    artifacts = SessionArtifact.objects.filter(user=request.user)
    from apps.analysis.services import purge_recording_derived_data

    for artifact in artifacts:
        purge_recording_derived_data(artifact)
        memory_storage.delete(artifact.object_key)
        artifact.status = SessionArtifact.Status.DELETED
        artifact.deleted_at = timezone.now()
    SessionArtifact.objects.bulk_update(artifacts, ["status", "deleted_at", "updated_at"])
    return redirect("recordings:consent")
