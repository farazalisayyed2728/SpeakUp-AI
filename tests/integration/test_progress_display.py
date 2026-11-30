import pytest
from django.urls import reverse
from django.utils import timezone

from apps.analytics.models import DailyActivity


@pytest.mark.django_db
def test_progress_displays_active_minutes_as_a_number(client, make_user):
    user = make_user(verified=True)
    DailyActivity.objects.create(
        user=user,
        local_date=timezone.localdate(),
        sessions_completed=2,
        active_seconds=180,
        xp_earned=53,
    )
    client.force_login(user)
    response = client.get(reverse("analytics:progress"))
    assert response.status_code == 200
    assert b'font-display text-3xl font-bold">3' in response.content
    assert b"&gt;True" not in response.content
