from celery import shared_task

from .services import abandon_stale_sessions


@shared_task(name="practice_sessions.abandon_stale_sessions", soft_time_limit=30, time_limit=45)
def abandon_stale_practice_sessions() -> int:
    return abandon_stale_sessions()
