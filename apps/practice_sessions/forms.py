from django import forms
from django.core.exceptions import ValidationError

from apps.practice.models import PracticeMode, PracticePrompt

from .models import PracticeSession

FIELD_CLASS = (
    "mt-1 block w-full rounded-xl border border-ink/20 bg-white px-3 py-2 text-ink "
    "focus:border-violet focus:outline-none"
)


class SessionSetupForm(forms.Form):
    difficulty = forms.ChoiceField(
        choices=PracticePrompt.Difficulty.choices,
        initial=PracticePrompt.Difficulty.MEDIUM,
    )
    prompt = forms.ModelChoiceField(queryset=PracticePrompt.objects.none(), required=False)
    style = forms.ChoiceField(
        choices=PracticeSession.Style.choices,
        initial=PracticeSession.Style.TYPED,
    )
    duration_minutes = forms.TypedChoiceField(
        choices=PracticeSession.Duration.choices,
        coerce=int,
        initial=PracticeSession.Duration.TWO_MINUTES,
    )

    def __init__(self, *args, mode: PracticeMode, **kwargs):
        super().__init__(*args, **kwargs)
        self.mode = mode
        self.fields["prompt"].queryset = PracticePrompt.objects.filter(
            mode=mode, is_active=True
        ).order_by("sort_order", "pk")
        self.fields["prompt"].empty_label = "Choose a random prompt"
        self.fields["prompt"].label_from_instance = lambda prompt: (
            f"{prompt.get_difficulty_display()}: {prompt.text}"
        )
        for field in self.fields.values():
            field.widget.attrs["class"] = FIELD_CLASS

    def clean(self):
        cleaned_data = super().clean()
        prompt = cleaned_data.get("prompt")
        difficulty = cleaned_data.get("difficulty")
        if prompt and prompt.difficulty != difficulty:
            self.add_error("prompt", "Choose a prompt with the selected difficulty.")
        return cleaned_data


class SessionActionForm(forms.Form):
    action = forms.CharField(widget=forms.HiddenInput)

    def clean_action(self):
        action = self.cleaned_data["action"]
        if action not in {"start", "pause", "resume"}:
            raise ValidationError("Choose a valid session action.")
        return action


class SessionFinishForm(forms.Form):
    action = forms.CharField(widget=forms.HiddenInput, initial="finish")
    rating = forms.ChoiceField(
        choices=[("", "Choose a rating"), *((str(value), str(value)) for value in range(1, 6))],
        required=False,
    )
    note = forms.CharField(
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 3, "class": FIELD_CLASS}),
    )

    def __init__(self, *args, style: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.style = style
        self.fields["rating"].widget.attrs["class"] = FIELD_CLASS

    def clean(self):
        cleaned_data = super().clean()
        rating = cleaned_data.get("rating")
        if self.style == PracticeSession.Style.SPEAK_ALOUD and not rating:
            self.add_error("rating", "Rate how the practice went before finishing.")
        return cleaned_data

    def clean_action(self):
        action = self.cleaned_data["action"]
        if action != "finish":
            raise ValidationError("Choose a valid session action.")
        return action


class SessionHistoryFilterForm(forms.Form):
    mode = forms.ChoiceField(required=False)
    status = forms.ChoiceField(required=False)
    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": FIELD_CLASS}),
    )
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date", "class": FIELD_CLASS}),
    )

    def __init__(self, *args, mode_choices, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["mode"].choices = [("", "All modes"), *mode_choices]
        self.fields["status"].choices = [
            ("", "All statuses"),
            *[
                (value, label)
                for value, label in PracticeSession.Status.choices
                if value != PracticeSession.Status.DELETED
            ],
        ]
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", FIELD_CLASS)

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get("start_date")
        end = cleaned_data.get("end_date")
        if start and end and start > end:
            self.add_error("end_date", "End date must be on or after the start date.")
        return cleaned_data
