import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from apps.profiles.models import UserProfile


def test_profile_update_saves_user_and_profile_but_not_email(client, make_user):
    user = make_user()
    client.force_login(user)

    response = client.post(
        reverse("profiles:profile"),
        {
            "full_name": "Ada Lovelace",
            "timezone": "Asia/Kolkata",
            "practice_focus": "Job interviews",
            "email": "changed@example.com",
        },
    )

    assert response.status_code == 302
    user.refresh_from_db()
    profile = UserProfile.objects.get(user=user)
    assert user.full_name == "Ada Lovelace"
    assert user.email == "ada@example.com"
    assert profile.timezone == "Asia/Kolkata"
    assert profile.practice_focus == "Job interviews"


def test_settings_change_is_reflected_in_rendered_page(client, make_user):
    user = make_user()
    client.force_login(user)

    response = client.post(
        reverse("profiles:settings"),
        {"daily_goal_minutes": "20", "reduce_motion": "on"},
        follow=True,
    )

    user.profile.refresh_from_db()
    assert user.profile.daily_goal_minutes == 20
    assert user.profile.reduce_motion is True
    assert b'data-reduce-motion="true"' in response.content
    assert b"Settings saved." in response.content


def test_reset_settings_restores_defaults(client, make_user):
    user = make_user()
    user.profile.daily_goal_minutes = 30
    user.profile.reduce_motion = True
    user.profile.save()
    client.force_login(user)

    response = client.post(
        reverse("profiles:settings"),
        {"action": "reset"},
        follow=True,
    )

    user.profile.refresh_from_db()
    assert user.profile.daily_goal_minutes == 10
    assert user.profile.reduce_motion is False
    assert b"Settings reset to defaults." in response.content


def test_dashboard_shows_selected_goal_and_no_invented_sessions(client, make_user):
    user = make_user()
    user.profile.daily_goal_minutes = 15
    user.profile.save()
    client.force_login(user)

    dashboard = client.get(reverse("core:dashboard"))
    sessions = client.get(reverse("core:recent-sessions"))

    assert b"15 minutes" in dashboard.content
    assert b"XP and streaks start with your first session" in dashboard.content
    assert b"No sessions yet" in sessions.content
    assert b"Start your first session" not in sessions.content


@pytest.mark.django_db
def test_new_superuser_gets_a_profile():
    user = get_user_model().objects.create_superuser(
        email="admin@example.com",
        password="a-strong-admin-password",
    )

    assert user.profile.timezone == "UTC"
    assert user.profile.daily_goal_minutes == 10
