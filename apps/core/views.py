from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.analytics.models import DailyActivity
from apps.gamification.models import LEVELS, UserAchievement, UserProgress, UserStreak
from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession
from apps.profiles.models import UserProfile


def _error_page(request, status, heading, message):
    return render(
        request,
        "core/error.html",
        {
            "heading": heading,
            "message": message,
            "request_id": getattr(request, "request_id", ""),
        },
        status=status,
    )


def bad_request(request, exception=None):
    return _error_page(
        request,
        400,
        "We couldn't read that request",
        "Please check the form and try again.",
    )


def permission_denied(request, exception=None):
    return _error_page(
        request,
        403,
        "You don't have access",
        "This page or resource isn't available.",
    )


def page_not_found(request, exception=None):
    return _error_page(
        request,
        404,
        "Page not found",
        "The link may have expired or the page may have moved.",
    )


def rate_limited(request, exception=None):
    return _error_page(
        request,
        429,
        "Too many attempts",
        "Please wait before trying this action again.",
    )


def server_error(request):
    return _error_page(
        request,
        500,
        "Something went wrong",
        "The app is still available. Please try again.",
    )


class LandingView(TemplateView):
    template_name = "core/landing.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        prompts = PracticePrompt.objects.filter(is_active=True).order_by("sort_order", "pk")
        modes = list(
            PracticeMode.objects.filter(is_active=True).prefetch_related(
                Prefetch("prompts", queryset=prompts)
            )
        )
        for mode in modes:
            active_prompts = list(mode.prompts.all())
            mode.example_prompt = active_prompts[0].text if active_prompts else ""
        ctx["modes"] = modes
        return ctx


def privacy(request):
    return render(request, "core/privacy.html")


def terms(request):
    return render(request, "core/terms.html")


def support(request):
    return render(request, "core/support.html")


@never_cache
@login_required
def dashboard(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    progress, _ = UserProgress.objects.get_or_create(user=request.user)
    streak, _ = UserStreak.objects.get_or_create(user=request.user)
    today = timezone.localdate()
    activity = DailyActivity.objects.filter(user=request.user, local_date=today).first()
    goal_seconds = profile.daily_goal_minutes * 60
    practiced_seconds = activity.active_seconds if activity else 0
    goal_percent = min(100, round(practiced_seconds * 100 / goal_seconds)) if goal_seconds else 0
    current_threshold = LEVELS[progress.level][0]
    next_level = progress.level + 1
    next_threshold = LEVELS[next_level][0] if next_level < len(LEVELS) else progress.total_xp
    if next_threshold == current_threshold:
        ring_percent = 100
    else:
        ring_percent = min(
            100,
            max(
                0,
                round(
                    (progress.total_xp - current_threshold)
                    * 100
                    / (next_threshold - current_threshold)
                ),
            ),
        )
    recent_achievements = (
        UserAchievement.objects.filter(user=request.user)
        .select_related("achievement")
        .order_by("-earned_at")[:3]
    )
    return render(
        request,
        "core/dashboard.html",
        {
            "profile": profile,
            "progress": progress,
            "streak": streak,
            "today_seconds": practiced_seconds,
            "goal_seconds": goal_seconds,
            "goal_percent": goal_percent,
            "ring_percent": ring_percent,
            "level_name": LEVELS[progress.level][1],
            "next_level_name": LEVELS[next_level][1]
            if next_level < len(LEVELS)
            else "Maximum level",
            "next_threshold": next_threshold,
            "recent_achievements": recent_achievements,
        },
    )


@never_cache
@login_required
@require_GET
def recent_sessions(request):
    sessions = (
        PracticeSession.objects.filter(user=request.user)
        .exclude(status=PracticeSession.Status.DELETED)
        .order_by("-created_at", "-pk")[:5]
    )
    return render(request, "core/_recent_sessions.html", {"sessions": sessions})
