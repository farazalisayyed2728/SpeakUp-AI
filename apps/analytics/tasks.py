from zoneinfo import ZoneInfo

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.practice_sessions.models import PracticeSession

from .models import DailyActivity


@shared_task(name="analytics.reconcile_activity", queue="scheduled")
def reconcile_activity() -> dict:
    drift = 0
    fixed = 0
    for user in get_user_model().objects.filter(is_active=True):
        profile = getattr(user, "profile", None)
        zone = ZoneInfo(profile.timezone) if profile and profile.timezone else ZoneInfo("UTC")
        source = {}
        sessions = PracticeSession.objects.filter(
            user=user,
            status=PracticeSession.Status.COMPLETED,
            closed_at__isnull=False,
        )
        for session in sessions:
            local_date = session.closed_at.astimezone(zone).date()
            row = source.setdefault(local_date, {"sessions": 0, "seconds": 0})
            row["sessions"] += 1
            row["seconds"] += session.active_seconds

        stored_dates = set(
            DailyActivity.objects.filter(user=user).values_list("local_date", flat=True)
        )
        if set(source) != stored_dates:
            drift += abs(len(set(source) - stored_dates) + len(stored_dates - set(source)))
        for local_date, totals in source.items():
            activity, _ = DailyActivity.objects.update_or_create(
                user=user,
                local_date=local_date,
                defaults={
                    "sessions_completed": totals["sessions"],
                    "active_seconds": totals["seconds"],
                },
            )
            if (
                activity.sessions_completed != totals["sessions"]
                or activity.active_seconds != totals["seconds"]
            ):
                fixed += 1
        DailyActivity.objects.filter(user=user).exclude(local_date__in=source).delete()
    return {"drift": drift, "fixed": fixed, "checked_at": timezone.now().isoformat()}
