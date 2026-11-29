from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Notification, ReminderPreference
from .services import read_unsubscribe_token


@login_required
def notifications_view(request):
    page = Paginator(
        Notification.objects.filter(user=request.user).order_by("-created_at", "-pk"),
        20,
    ).get_page(request.GET.get("page"))
    unread = Notification.objects.filter(user=request.user, read_at__isnull=True).count()
    return render(request, "notifications/list.html", {"page": page, "unread": unread})


@login_required
def unread_count_view(request):
    count = Notification.objects.filter(user=request.user, read_at__isnull=True).count()
    return JsonResponse({"count": count})


@login_required
@require_POST
def mark_read_view(request, notification_id):
    notification = get_object_or_404(Notification, pk=notification_id, user=request.user)
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    return redirect("notifications:list")


@login_required
@require_POST
def mark_all_read_view(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(
        read_at=timezone.now()
    )
    return redirect("notifications:list")


def unsubscribe_confirm_view(request, token):
    if request.method == "POST":
        try:
            user_id = read_unsubscribe_token(token)
        except Exception:
            return render(request, "notifications/unsubscribe.html", {"invalid": True}, status=400)
        with transaction.atomic():
            preference, _ = ReminderPreference.objects.select_for_update().get_or_create(
                user_id=user_id
            )
            preference.enabled = False
            preference.save(update_fields=["enabled", "updated_at"])
        return render(request, "notifications/unsubscribe.html", {"confirmed": True})
    try:
        read_unsubscribe_token(token)
    except Exception:
        return render(request, "notifications/unsubscribe.html", {"invalid": True}, status=400)
    return render(request, "notifications/unsubscribe.html", {"token": token})
