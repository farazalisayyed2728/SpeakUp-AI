import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

app = Celery("speakup")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
app.conf.beat_schedule = {
    "abandon-stale-practice-sessions": {
        "task": "practice_sessions.abandon_stale_sessions",
        "schedule": crontab(minute="*/15"),
        "options": {"queue": "scheduled"},
    },
    "email-sweeper": {
        "task": "notifications.sweep_outbox",
        "schedule": crontab(minute="*/3"),
        "options": {"queue": "scheduled"},
    },
    "reminder-dispatch": {
        "task": "notifications.dispatch_reminders",
        "schedule": crontab(minute="*/15"),
        "options": {"queue": "scheduled"},
    },
    "notification-retention": {
        "task": "notifications.cleanup",
        "schedule": crontab(minute=10, hour=3),
        "options": {"queue": "scheduled"},
    },
    "analytics-reconciliation": {
        "task": "analytics.reconcile_activity",
        "schedule": crontab(minute=15, hour=3),
        "options": {"queue": "scheduled"},
    },
    "recording-expiry": {
        "task": "recordings.expire_recordings",
        "schedule": crontab(minute=30, hour=3),
        "options": {"queue": "heavy"},
    },
    "recording-deletion-retry": {
        "task": "recordings.retry_deletions",
        "schedule": crontab(minute="*/15"),
        "options": {"queue": "heavy"},
    },
    "account-email-sweep": {
        "task": "accounts.sweep_verification_email",
        "schedule": crontab(minute="*/3"),
        "options": {"queue": "scheduled"},
    },
}
