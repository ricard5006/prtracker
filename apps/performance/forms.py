from __future__ import annotations

from django import forms
from django.db.models import Q
from django.utils import timezone

from apps.movements.models import MeasurementType, Movement
from apps.training.models import TrainingSession

from .models import PerformanceEntry
from .services import ALL_UNIT_CHOICES


def movements_for_entries(user, include_movement_id: int | None = None):
    """Movimientos disponibles para registrar, excluyendo los archivados."""
    archived_filter = Q(is_archived=False)
    if include_movement_id:
        archived_filter |= Q(pk=include_movement_id)
    return (
        Movement.objects.available_for(user)
        .with_archived(user)
        .filter(archived_filter)
        .select_related("category")
        .order_by("-is_system", "name")
    )


class PerformanceEntryForm(forms.ModelForm):
    movement = forms.ModelChoiceField(
        queryset=Movement.objects.none(),
        label="Movimiento",
        empty_label="Selecciona un movimiento",
        widget=forms.Select(attrs={"class": "form-select form-select-lg"}),
    )
    result_value = forms.DecimalField(
        label="Resultado",
        max_digits=10,
        decimal_places=3,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control form-control-lg",
                "step": "any",
                "min": "0",
                "inputmode": "decimal",
                "placeholder": "Ej. 225",
                "autocomplete": "off",
            }
        ),
    )
    unit = forms.ChoiceField(
        label="Unidad",
        choices=ALL_UNIT_CHOICES,
        widget=forms.Select(attrs={"class": "form-select form-select-lg"}),
    )
    repetitions = forms.TypedChoiceField(
        label="Repeticiones",
        choices=[("", "—")] + [(i, f"{i} repetición{'es' if i > 1 else ''}") for i in range(1, 21)],
        coerce=int,
        empty_value=None,
        required=False,
        widget=forms.Select(attrs={"class": "form-select form-select-lg"}),
    )
    is_unbroken = forms.BooleanField(
        label="Sin interrupción (unbroken)",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    performed_at = forms.DateTimeField(
        label="Fecha y hora",
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"],
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )
    session = forms.ModelChoiceField(
        queryset=TrainingSession.objects.none(),
        label="Entrenamiento",
        required=False,
        empty_label="Sin sesión (registro rápido)",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    notes = forms.CharField(
        label="Observaciones",
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "¿Cómo te sentiste? ¿Nuevo PR? ¿Algo que recordar?",
            }
        ),
    )
    visibility = forms.ChoiceField(
        label="Visibilidad",
        choices=PerformanceEntry.Visibility.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = PerformanceEntry
        fields = [
            "movement",
            "result_value",
            "unit",
            "repetitions",
            "is_unbroken",
            "performed_at",
            "session",
            "notes",
            "visibility",
        ]
        help_texts = {
            "result_value": "",
            "repetitions": "Solo aplica para movimientos de peso: indica si fue 1RM, 3RM, 5RM...",
            "is_unbroken": "Solo aplica a movimientos de repeticiones. Se compara por separado.",
            "performed_at": "Puedes registrar un logro de hoy o de una fecha pasada.",
            "visibility": "Privado: solo tú lo ves. Público: puede aparecer en tu perfil si lo compartes.",
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if self.instance.user_id is None:
            self.instance.user = user

        include_movement_id = self.instance.movement_id if self.instance.pk else None
        movements = movements_for_entries(user, include_movement_id)
        self.fields["movement"].queryset = movements
        self.fields["session"].queryset = TrainingSession.objects.filter(
            user=user
        ).order_by("-session_date")

        preferred_unit = user.profile.preferred_weight_unit

        if not self.is_bound:
            if self.instance.pk:
                self.initial.setdefault("performed_at", timezone.localtime(self.instance.performed_at))
                self.initial.setdefault("unit", self.instance.unit)
            else:
                movement = self.initial.get("movement")
                if isinstance(movement, int):
                    movement = movements.filter(pk=movement).first()
                if movement is None:
                    movement = (
                        movements.filter(name__iexact="Deadlift").first()
                        or movements.first()
                    )
                    self.initial["movement"] = movement
                if movement is not None:
                    if movement.measurement_type == MeasurementType.LOAD:
                        self.initial["unit"] = preferred_unit
                        self.initial["repetitions"] = 1
                    else:
                        self.initial["unit"] = movement.default_unit
                if not self.initial.get("performed_at"):
                    self.initial["performed_at"] = timezone.localtime().strftime(
                        "%Y-%m-%dT%H:%M"
                    )
                self.initial.setdefault("repetitions", 1)

    def clean(self):
        cleaned = super().clean()
        session = cleaned.get("session")
        if session is not None and session.user_id != self.user.id:
            self.add_error("session", "No puedes asociar un resultado a una sesión de otro usuario.")
        return cleaned
