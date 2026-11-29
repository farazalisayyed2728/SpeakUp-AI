from django import forms

from apps.accounts.forms import INPUT_CLASS

from .models import ReminderPreference


class ReminderForm(forms.ModelForm):
    class Meta:
        model = ReminderPreference
        fields = ["enabled", "channel", "reminder_time", "frequency", "only_if_not_practised"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "h-5 w-5 accent-violet"
                if isinstance(field.widget, forms.CheckboxInput)
                else INPUT_CLASS
            )
