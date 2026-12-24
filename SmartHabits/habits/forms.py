
from django import forms

from .csv_service import MAX_CSV_BYTES


class HabitCSVUploadForm(forms.Form):
    csv_file = forms.FileField(
        label="Choose a CSV file",
        help_text="UTF-8 CSV file, maximum size 2 MB.",
    )

    def clean_csv_file(self):
        uploaded_file = self.cleaned_data["csv_file"]

        if uploaded_file.size > MAX_CSV_BYTES:
            raise forms.ValidationError(
                "The uploaded file must not exceed 2 MB."
            )

        if not uploaded_file.name.lower().endswith(".csv"):
            raise forms.ValidationError(
                "Please upload a file with a .csv extension."
            )

        return uploaded_file


from .models import Habit, HabitLog, YesNoHabit, NumericHabit


class HabitBaseForm(forms.ModelForm):
    """Common fields for creating habits."""

    class Meta:
        model = Habit
        fields = ["title", "description", "is_active"]
        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "e.g. Morning Exercise",
            }),
            "description": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user


class YesNoHabitForm(HabitBaseForm):
    """Form for habits completed with yes or no."""

    def save(self, commit=True):
        habit = YesNoHabit(**self.cleaned_data)
        habit.user = self.user

        if commit:
            habit.save()

        return habit


class NumericHabitForm(HabitBaseForm):
    """Form for habits with a numeric target."""

    target = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
        }),
    )

    unit = forms.CharField(
        max_length=30,
        initial="units",
        widget=forms.TextInput(attrs={
            "class": "form-control",
        }),
    )

    def save(self, commit=True):
        habit = NumericHabit(
            title=self.cleaned_data["title"],
            description=self.cleaned_data["description"],
            is_active=self.cleaned_data["is_active"],
            user=self.user,
            target=self.cleaned_data["target"],
            unit=self.cleaned_data["unit"],
        )

        if commit:
            habit.save()

        return habit


class HabitLogForm(forms.ModelForm):
    """Form for recording daily habit progress."""

    class Meta:
        model = HabitLog
        fields = ["date", "is_completed", "value", "notes"]
        widgets = {
            "date": forms.DateInput(attrs={
                "type": "date",
                "class": "form-control",
            }),
            "is_completed": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "value": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
            }),
            "notes": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 2,
            }),
        }
