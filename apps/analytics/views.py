from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from apps.gamification.models import (
    LEVELS,
    Achievement,
    UserAchievement,
    UserProgress,
    UserStreak,
)

from .models import DailyActivity


@never_cache
@login_required
def progress_view(request):
    view = request.GET.get("view", "week")
    end = timezone.localdate()
    start = end - timedelta(days=29 if view == "month" else 6)
    rows = list(
        DailyActivity.objects.filter(user=request.user, local_date__range=(start, end)).order_by(
            "local_date"
        )
    )
    by_date = {row.local_date: row for row in rows}
    days = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        activity = by_date.get(day)
        days.append(
            {
                "date": day,
                "sessions": activity.sessions_completed if activity else None,
                "seconds": activity.active_seconds if activity else None,
                "xp": activity.xp_earned if activity else None,
            }
        )
    totals = DailyActivity.objects.filter(
        user=request.user, local_date__range=(start, end)
    ).aggregate(
        sessions=Sum("sessions_completed"),
        seconds=Sum("active_seconds"),
        xp=Sum("xp_earned"),
    )
    totals["minutes"] = ((totals["seconds"] or 0) + 59) // 60
    max_seconds = max([day["seconds"] or 0 for day in days] + [1])
    chart_points = []
    for index, day in enumerate(days):
        x = 40 + (700 * index / max(1, len(days) - 1))
        seconds = day["seconds"] or 0
        y = 180 - (130 * seconds / max_seconds)
        chart_points.append(f"{x:.0f},{y:.0f}")
    progress, _ = UserProgress.objects.get_or_create(user=request.user)
    streak, _ = UserStreak.objects.get_or_create(user=request.user)
    return render(
        request,
        "analytics/progress.html",
        {
            "view": view,
            "days": days,
            "totals": totals,
            "progress": progress,
            "streak": streak,
            "levels": LEVELS,
            "chart_points": " ".join(chart_points),
        },
    )


@never_cache
@login_required
def achievements_view(request):
    earned_ids = set(
        UserAchievement.objects.filter(user=request.user).values_list("achievement_id", flat=True)
    )
    achievements = Achievement.objects.all().order_by("tier", "rule_value")
    return render(
        request,
        "analytics/achievements.html",
        {"achievements": achievements, "earned_ids": earned_ids},
    )
