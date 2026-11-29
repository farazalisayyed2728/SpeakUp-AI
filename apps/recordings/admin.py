from django.contrib import admin

from .models import ConsentRecord, SessionArtifact


@admin.register(SessionArtifact)
class SessionArtifactAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "session", "status", "size_bytes", "created_at")
    list_filter = ("status", "detected_type")
    readonly_fields = ("object_key", "checksum", "size_bytes", "actual_duration_seconds")


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "purpose", "wording_version", "agreed_at", "withdrawn_at")
    list_filter = ("purpose",)
