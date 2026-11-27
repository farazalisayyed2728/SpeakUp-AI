from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import services
from .forms import ProfileForm, SettingsForm
from .models import UserProfile


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def profile_view(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    form = ProfileForm(
        request.POST or None,
        initial={
            "full_name": request.user.full_name,
            "timezone": profile.timezone,
            "practice_focus": profile.practice_focus,
        },
    )
    if request.method == "POST" and form.is_valid():
        services.update_profile(user=request.user, **form.cleaned_data)
        messages.success(request, "Profile saved.")
        return redirect("profiles:profile")
    return render(request, "profiles/profile.html", {"form": form, "profile": profile})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def settings_view(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == "POST" and request.POST.get("action") == "reset":
        services.reset_settings(user=request.user)
        messages.success(request, "Settings reset to defaults.")
        return redirect("profiles:settings")

    form = SettingsForm(
        request.POST or None,
        initial={
            "daily_goal_minutes": profile.daily_goal_minutes,
            "reduce_motion": profile.reduce_motion,
        },
    )
    if request.method == "POST" and form.is_valid():
        services.update_settings(user=request.user, **form.cleaned_data)
        messages.success(request, "Settings saved.")
        return redirect("profiles:settings")
    return render(request, "profiles/settings.html", {"form": form, "profile": profile})
