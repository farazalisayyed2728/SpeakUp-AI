from django.contrib import admin

from .models import PracticeMode, PracticePrompt


class PracticePromptInline(admin.TabularInline):
    model = PracticePrompt
    extra = 0
    fields = ("text", "difficulty", "sort_order", "is_active")


@admin.register(PracticeMode)
class PracticeModeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name", "blurb")
    inlines = (PracticePromptInline,)


@admin.register(PracticePrompt)
class PracticePromptAdmin(admin.ModelAdmin):
    list_display = ("text", "mode", "difficulty", "sort_order", "is_active")
    list_filter = ("mode", "difficulty", "is_active")
    list_editable = ("difficulty", "sort_order", "is_active")
    search_fields = ("text", "mode__name")
