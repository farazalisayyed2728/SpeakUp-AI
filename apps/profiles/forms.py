from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django import forms

from apps.accounts.forms import INPUT_CLASS

from .models import UserProfile


class StyledProfileForm(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "h-5 w-5 accent-violet"
                if isinstance(field.widget, forms.CheckboxInput)
                else INPUT_CLASS
            )


class ProfileForm(StyledProfileForm):
    full_name = forms.CharField(label="Full name", max_length=150)
    timezone = forms.CharField(
        label="Time zone",
        max_length=64,
        help_text="Use an IANA time zone, such as Asia/Kolkata or America/New_York.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
    )
    practice_focus = forms.CharField(
        label="What are you practising for?",
        max_length=250,
        required=False,
        widget=forms.TextInput(
            attrs={"placeholder": "For example, job interviews or everyday conversation"}
        ),
    )

    def clean_timezone(self):
        value = self.cleaned_data["timezone"].strip()
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise forms.ValidationError("Enter a valid IANA time zone.") from exc
        return value

    def clean_full_name(self):
        return self.cleaned_data["full_name"].strip()


class SettingsForm(StyledProfileForm):
    daily_goal_minutes = forms.TypedChoiceField(
        label="Daily practice goal",
        choices=UserProfile.DAILY_GOAL_CHOICES,
        coerce=int,
    )
    reduce_motion = forms.BooleanField(
        label="Reduce motion",
        required=False,
        help_text="Use gentler visual motion and disable decorative animations.",
        widget=forms.CheckboxInput(attrs={"role": "switch"}),
    )
