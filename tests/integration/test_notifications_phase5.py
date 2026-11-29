import pytest
from django.db import IntegrityError
from django.urls import reverse

from apps.notifications.models import Notification, OutboundEmail, ReminderPreference
from apps.notifications.services import make_unsubscribe_token


@pytest.mark.django_db
def test_notification_permissions_and_mark_read(client, make_user):
    user = make_user(verified=True)
    other = make_user(email="other@example.com", verified=True)
    item = Notification.objects.create(
        user=user, kind="welcome", title="Welcome", body="Ready", link="/practice/"
    )
    other_item = Notification.objects.create(
        user=other, kind="welcome", title="Welcome", body="Ready"
    )
    client.force_login(user)

    assert client.post(reverse("notifications:mark-read", args=[other_item.pk])).status_code == 404
    assert client.post(reverse("notifications:mark-read", args=[item.pk])).status_code == 302
    item.refresh_from_db()
    assert item.read_at is not None


@pytest.mark.django_db
def test_unsubscribe_requires_confirm(client, make_user):
    user = make_user(verified=True)
    preference = ReminderPreference.objects.create(user=user, enabled=True)
    token = make_unsubscribe_token(user.pk)
    url = reverse("notifications:unsubscribe-confirm", args=[token])

    assert client.get(url).status_code == 200
    preference.refresh_from_db()
    assert preference.enabled is True
    assert client.post(url).status_code == 200
    preference.refresh_from_db()
    assert preference.enabled is False


@pytest.mark.django_db
def test_outbox_idempotency_key_is_unique(make_user):
    user = make_user(verified=True)
    OutboundEmail.objects.create(
        kind="verification",
        user=user,
        recipient=user.email,
        idempotency_key="verification:test",
    )
    with pytest.raises(IntegrityError):
        OutboundEmail.objects.create(
            kind="verification",
            user=user,
            recipient=user.email,
            idempotency_key="verification:test",
        )
