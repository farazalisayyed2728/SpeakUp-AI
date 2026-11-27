import pytest

from apps.profiles.forms import ProfileForm, SettingsForm
from apps.profiles.models import UserProfile


def test_profile_form_accepts_valid_timezone_and_trims_name():
    form = ProfileForm(
        data={
            "full_name": " Ada Lovelace ",
            "timezone": "Asia/Kolkata",
            "practice_focus": "  Interviews  ",
        }
    )

    assert form.is_valid()
    assert form.cleaned_data["full_name"] == "Ada Lovelace"
    assert form.cleaned_data["timezone"] == "Asia/Kolkata"
    assert form.cleaned_data["practice_focus"] == "Interviews"


def test_profile_form_rejects_unknown_timezone():
    form = ProfileForm(data={"full_name": "Ada", "timezone": "Not/A_Timezone"})

    assert not form.is_valid()
    assert "timezone" in form.errors


@pytest.mark.parametrize("minutes", [5, 10, 15, 20, 30])
def test_settings_form_accepts_each_daily_goal(minutes):
    form = SettingsForm(data={"daily_goal_minutes": str(minutes), "reduce_motion": "on"})

    assert form.is_valid()
    assert form.cleaned_data["daily_goal_minutes"] == minutes
    assert form.cleaned_data["reduce_motion"] is True


def test_settings_form_rejects_unlisted_daily_goal():
    form = SettingsForm(data={"daily_goal_minutes": "7"})

    assert not form.is_valid()
    assert "daily_goal_minutes" in form.errors


def test_daily_goal_default_is_ten_minutes():
    assert UserProfile._meta.get_field("daily_goal_minutes").default == 10
