from django.db.models import Sum

from apps.practice_sessions.models import PracticeSession

from .models import DailyActivity


def reconcile_user(user) -> dict:
    rows = (
        PracticeSession.objects.filter(user=user, status=PracticeSession.Status.COMPLETED)
        .exclude(closed_at__isnull=True)
    )
    # Local dates are stored only in DailyActivity by the reward service.
    stored = DailyActivity.objects.filter(user=user)
    return {
        "stored_days": stored.count(),
        "stored_sessions": stored.aggregate(total=Sum("sessions_completed"))["total"] or 0,
        "source_sessions": rows.count(),
        "drift": stored.aggregate(total=Sum("sessions_completed"))["total"] or 0 - rows.count(),
    }
