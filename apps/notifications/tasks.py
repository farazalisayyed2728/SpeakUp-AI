import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.practice_sessions.models import PracticeSession

from .models import Notification, OutboundEmail, ReminderDispatch, ReminderPreference
from .services import make_unsubscribe_token, safe_internal_link

logger = logging.getLogger(__name__)


def enqueue_outbound(
    user, *, kind: str, idempotency_key: str, payload: dict | None = None
) -> OutboundEmail:
    email, _ = OutboundEmail.objects.get_or_create(
        idempotency_key=idempotency_key,
        defaults={
            "kind": kind,
            "user": user,
            "recipient": user.email,
            "payload": payload or {},
        },
    )
    return email


def dispatch_outbound(email: OutboundEmail) -> str:
    if email.status == OutboundEmail.Status.SENT:
        return "skipped"
    email.status = OutboundEmail.Status.SENDING
    email.attempt_count += 1
    email.save(update_fields=["status", "attempt_count"])

    try:
        subject, body, headers = _build_email(email)
        message = EmailMultiAlternatives(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [email.recipient],
            headers=headers,
        )
        message.send(fail_silently=False)
    except Exception as exc:
        if email.attempt_count >= 5:
            email.status = OutboundEmail.Status.FAILED
        else:
            email.status = OutboundEmail.Status.PENDING
            email.next_attempt_at = timezone.now() + timedelta(
                minutes=min(30, 2**email.attempt_count)
            )
        email.last_error = str(exc)[:500].replace("\n", " ")
        email.save(update_fields=["status", "last_error", "next_attempt_at"])
        raise

    email.status = OutboundEmail.Status.SENT
    email.sent_at = timezone.now()
    email.last_error = ""
    email.save(update_fields=["status", "sent_at", "last_error"])
    return "sent"


def _absolute(path: str) -> str:
    return settings.SITE_URL.rstrip("/") + safe_internal_link(path)


def _build_email(email: OutboundEmail):
    user = email.user
    if email.kind == "verification":
        link = _absolute(email.payload["link"])
        body = render_to_string(
            "emails/verify.txt",
            {"user": user, "site_url": settings.SITE_URL, "link": link, "hours": 24},
        )
        return "Confirm your SpeakUp AI email", body, {}
    if email.kind == "password_reset":
        link = _absolute(email.payload["link"])
        body = render_to_string(
            "emails/reset.txt",
            {"user": user, "site_url": settings.SITE_URL, "link": link, "minutes": 60},
        )
        return "Reset your SpeakUp AI password", body, {}
    if email.kind == "already_registered":
        login_url = _absolute(reverse("accounts:login"))
        reset_url = _absolute(reverse("accounts:password-forgot"))
        body = render_to_string(
            "emails/already_registered.txt",
            {
                "user": user,
                "site_url": settings.SITE_URL,
                "login_url": login_url,
                "reset_url": reset_url,
            },
        )
        return "You already have a SpeakUp AI account", body, {}
    if email.kind == "reminder":
        token = make_unsubscribe_token(user.pk)
        unsubscribe_url = _absolute(
            reverse("notifications:unsubscribe-confirm", kwargs={"token": token})
        )
        body = render_to_string(
            "emails/reminder.txt", {"user": user, "unsubscribe_url": unsubscribe_url}
        )
        headers = {
            "List-Unsubscribe": f"<{unsubscribe_url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }
        return "A gentle reminder to practise", body, headers
    raise ValueError(f"Unknown outbound email kind: {email.kind}")


@shared_task(
    name="notifications.send_email",
    queue="default",
    autoretry_for=(OSError,),
    retry_backoff=True,
    max_retries=5,
)
def send_outbound_email(email_id: int) -> str:
    email = OutboundEmail.objects.filter(pk=email_id).first()
    if email is None:
        return "skipped"
    return dispatch_outbound(email)


@shared_task(name="notifications.sweep_outbox", queue="scheduled")
def sweep_outbox() -> int:
    cutoff = timezone.now() - timedelta(minutes=3)
    queued = 0
    for email in OutboundEmail.objects.filter(
        status=OutboundEmail.Status.PENDING,
        next_attempt_at__lte=timezone.now(),
        created_at__lte=cutoff,
    ):
        try:
            send_outbound_email.apply_async(args=[email.pk], queue="default")
            queued += 1
        except Exception:
            logger.exception("Could not requeue outbound email %s", email.pk)
    return queued


@shared_task(name="notifications.dispatch_reminders", queue="scheduled")
def dispatch_reminders() -> int:
    dispatched = 0
    from zoneinfo import ZoneInfo

    for preference in ReminderPreference.objects.select_related("user", "user__profile").filter(
        enabled=True, paused=False
    ):
        try:
            zone = ZoneInfo(preference.user.profile.timezone)
        except Exception:
            zone = ZoneInfo("UTC")
        now = timezone.now().astimezone(zone)
        if now.strftime("%H:%M") < preference.reminder_time.strftime("%H:%M"):
            continue
        if (
            now.strftime("%H:%M") != preference.reminder_time.strftime("%H:%M")
            and (
                now
                - now.replace(
                    hour=preference.reminder_time.hour, minute=preference.reminder_time.minute
                )
            ).total_seconds()
            >= 15 * 60
        ):
            continue
        if preference.frequency == ReminderPreference.Frequency.WEEKDAYS and now.weekday() >= 5:
            continue
        if (
            preference.frequency == ReminderPreference.Frequency.THREE_TIMES
            and now.weekday() not in {0, 2, 4}
        ):
            continue
        if preference.only_if_not_practised:
            practised = PracticeSession.objects.filter(
                user=preference.user,
                status=PracticeSession.Status.COMPLETED,
                closed_at__date=now.date(),
            ).exists()
            if practised:
                if preference.ignored_count:
                    preference.ignored_count = 0
                    preference.save(update_fields=["ignored_count"])
                continue
        dispatch, created = ReminderDispatch.objects.get_or_create(
            preference=preference,
            user=preference.user,
            local_day=now.date(),
            defaults={"channel": preference.channel},
        )
        if not created:
            continue
        preference.ignored_count += 1
        if preference.ignored_count >= 7:
            preference.paused = True
        preference.save(update_fields=["ignored_count", "paused"])
        if preference.paused:
            Notification.objects.get_or_create(
                user=preference.user,
                kind="reminder_paused",
                defaults={
                    "title": "Practice reminders paused",
                    "body": (
                        "We paused your reminders after several quiet days. "
                        "You can turn them back on anytime."
                    ),
                    "link": "/profiles/settings/",
                },
            )
        if preference.channel in {
            ReminderPreference.Channel.IN_APP,
            ReminderPreference.Channel.BOTH,
        }:
            Notification.objects.create(
                user=preference.user,
                kind="reminder",
                title="Time for a gentle practice check-in",
                body="A few minutes are enough. Choose a prompt whenever you're ready.",
                link=safe_internal_link(reverse("practice:modes")),
            )
        if preference.channel in {
            ReminderPreference.Channel.EMAIL,
            ReminderPreference.Channel.BOTH,
        }:
            email = enqueue_outbound(
                preference.user,
                kind="reminder",
                idempotency_key=f"reminder:{preference.user_id}:{now.date()}",
            )
            send_outbound_email.apply_async(args=[email.pk], queue="default")
        dispatched += 1
    return dispatched


@shared_task(name="notifications.cleanup", queue="scheduled")
def cleanup() -> dict:
    notification_cutoff = timezone.now() - timedelta(days=90)
    email_cutoff = timezone.now() - timedelta(days=30)
    notifications_deleted, _ = Notification.objects.filter(
        read_at__isnull=False, read_at__lt=notification_cutoff
    ).delete()
    emails_deleted, _ = OutboundEmail.objects.filter(
        status=OutboundEmail.Status.SENT, sent_at__lt=email_cutoff
    ).delete()
    return {"notifications_deleted": notifications_deleted, "emails_deleted": emails_deleted}
