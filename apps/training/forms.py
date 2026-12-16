from __future__ import annotations

from django import forms
from django.utils import timezone

from .models import TrainingSession


class TrainingSessionForm(forms.ModelForm):
    class Meta:
        model = TrainingSession
        fields = ["title", "session_date", "notes"]
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Ej. Fuerza + conditioning",
                }
            ),
            "session_date": forms.DateTimeInput(
                attrs={"class": "form-control", "type": "datetime-local"},
                format="%Y-%m-%dT%H:%M",
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "WOD, sensaciones, objetivos...",
                }
            ),
        }
        help_texts = {
            "title": "Opcional. Te ayuda a encontrar la sesión después.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["session_date"].input_formats = ["%Y-%m-%dT%H:%M"]
        if not self.is_bound and not self.initial.get("session_date"):
            self.initial["session_date"] = timezone.localtime().strftime(
                "%Y-%m-%dT%H:%M"
            )
