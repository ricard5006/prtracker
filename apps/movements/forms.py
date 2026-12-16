from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from .models import Movement, MovementCategory


class MovementForm(forms.ModelForm):
    class Meta:
        model = Movement
        fields = ["name", "category", "measurement_type", "description", "is_shared"]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Ej. Power Snatch, Box Jumps, Muscle Up",
                }
            ),
            "category": forms.Select(attrs={"class": "form-select"}),
            "measurement_type": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Notas o estándar que usas para medirlo (opcional).",
                }
            ),
            "is_shared": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, owner=None, **kwargs):
        self.owner = owner
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = MovementCategory.objects.all()
        self.fields["is_shared"].help_text = (
            "Si lo activas, otros atletas podrán usar este movimiento. Tú sigues siendo el único que puede editarlo."
        )
        if self.instance.pk and self.instance.has_entries:
            self.fields["measurement_type"].disabled = True
            self.fields["measurement_type"].help_text = (
                "No se puede cambiar: el movimiento ya tiene registros."
            )

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if len(name) < 2:
            raise ValidationError("El nombre debe tener al menos 2 caracteres.")
        qs = Movement.objects.filter(name__iexact=name)
        if self.owner is not None:
            qs = qs.filter(owner=self.owner)
        else:
            qs = qs.filter(owner__isnull=True)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Ya tienes un movimiento con ese nombre.")
        return name

    def save(self, commit=True):
        movement = super().save(commit=False)
        if movement.pk is None:
            movement.owner = self.owner
            movement.is_system = False
        if commit:
            movement.save()
        return movement
