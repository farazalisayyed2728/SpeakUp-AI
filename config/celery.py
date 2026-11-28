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
    }
}
