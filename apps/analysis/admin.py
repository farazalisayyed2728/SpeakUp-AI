from django.contrib import admin

from .models import AIUsageRecord, AnalysisJob


@admin.register(AnalysisJob)
class AnalysisJobAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "provider", "attempts", "created_at")
    list_filter = ("status", "provider")


@admin.register(AIUsageRecord)
class AIUsageRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "provider", "model", "status", "latency_ms", "created_at")
