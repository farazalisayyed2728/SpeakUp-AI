from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.practice.models import PracticeMode, PracticePrompt
from apps.practice_sessions.models import PracticeSession
from apps.profiles.models import UserProfile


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


@never_cache
@login_required
def dashboard(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    return render(request, "core/dashboard.html", {"profile": profile})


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
