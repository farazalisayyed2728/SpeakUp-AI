import pytest
from django.test import Client
from django.urls import reverse


@pytest.mark.parametrize(
    "url_name",
    [
        "core:dashboard",
        "profiles:profile",
        "profiles:settings",
        "core:recent-sessions",
    ],
)
def test_new_pages_require_login(client, url_name):
    response = client.get(reverse(url_name))

    assert response.status_code == 302
    assert response.url.startswith("/accounts/login/")


@pytest.mark.parametrize(
    ("url_name", "data"),
    [
        (
            "profiles:profile",
            {
                "full_name": "Changed",
                "timezone": "UTC",
                "practice_focus": "",
            },
        ),
        ("profiles:settings", {"daily_goal_minutes": "15"}),
        ("profiles:settings", {"action": "reset"}),
    ],
)
def test_profile_and_settings_posts_require_csrf(make_user, url_name, data):
    user = make_user()
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)

    response = client.post(reverse(url_name), data)

    assert response.status_code == 403


def test_profile_update_cannot_change_another_user_or_email(client, make_user):
    owner = make_user(email="owner@example.com")
    other = make_user(email="other@example.com", full_name="Original name")
    client.force_login(owner)

    response = client.post(
        reverse("profiles:profile"),
        {
            "full_name": "Owner updated",
            "timezone": "UTC",
            "practice_focus": "",
            "user_id": other.pk,
            "email": "attacker@example.com",
        },
    )

    owner.refresh_from_db()
    other.refresh_from_db()
    assert response.status_code == 302
    assert owner.full_name == "Owner updated"
    assert owner.email == "owner@example.com"
    assert other.full_name == "Original name"
    assert other.email == "other@example.com"
