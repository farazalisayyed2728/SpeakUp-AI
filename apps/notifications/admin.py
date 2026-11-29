from django.contrib import admin
from django.utils import timezone

from .models import Notification, OutboundEmail, ReminderPreference


@admin.register(OutboundEmail)
class OutboundEmailAdmin(admin.ModelAdmin):
    list_display = ("kind", "recipient", "status", "attempt_count", "created_at", "sent_at")
    list_filter = ("status", "kind")
    actions = ["retry"]

    @admin.action(description="Retry selected failed emails")
    def retry(self, request, queryset):
        queryset.filter(status=OutboundEmail.Status.FAILED).update(
            status=OutboundEmail.Status.PENDING,
            next_attempt_at=timezone.now(),
            last_error="",
        )


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "title", "created_at", "read_at")
    list_filter = ("kind",)


@admin.register(ReminderPreference)
class ReminderPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "enabled", "channel", "reminder_time", "frequency", "paused")
