from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone


class PerformanceEntry(models.Model):
    class Visibility(models.TextChoices):
        PRIVATE = "PRIVATE", "Privado"
        PUBLIC = "PUBLIC", "Público"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="performance_entries",
        verbose_name="usuario",
    )
    session = models.ForeignKey(
        "training.TrainingSession",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="entries",
        verbose_name="entrenamiento",
        help_text="Opcional: deja vacío para un registro rápido.",
    )
    movement = models.ForeignKey(
        "movements.Movement",
        on_delete=models.PROTECT,
        related_name="performance_entries",
        verbose_name="movimiento",
    )
    result_value = models.DecimalField(
        "resultado", max_digits=10, decimal_places=3
    )
    unit = models.CharField("unidad", max_length=8)
    normalized_value = models.DecimalField(
        "valor normalizado",
        max_digits=14,
        decimal_places=4,
        default=Decimal("0"),
        editable=False,
    )
    repetitions = models.PositiveSmallIntegerField(
        "repeticiones", null=True, blank=True
    )
    is_unbroken = models.BooleanField("sin interrupción", default=False)
    duration_seconds = models.PositiveIntegerField(
        "duración (segundos)", null=True, blank=True
    )
    notes = models.TextField("observaciones", blank=True)
    performed_at = models.DateTimeField("fecha del resultado", default=timezone.now)
    visibility = models.CharField(
        "visibilidad",
        max_length=7,
        choices=Visibility.choices,
        default=Visibility.PRIVATE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "resultado"
        verbose_name_plural = "resultados"
        ordering = ["-performed_at", "-id"]
        indexes = [
            models.Index(fields=["user", "-performed_at"]),
            models.Index(fields=["user", "movement", "-performed_at"]),
            models.Index(fields=["movement", "visibility"]),
            models.Index(fields=["session", "user"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(result_value__gt=0),
                name="performance_result_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(normalized_value__gte=0),
                name="performance_normalized_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.movement} · {self.result_value} {self.unit}"

    def clean(self):
        super().clean()
        from .services import normalize_entry_fields

        normalize_entry_fields(self)

    def save(self, *args, **kwargs):
        from .services import normalize_entry_fields

        normalize_entry_fields(self)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return reverse("entry_edit", kwargs={"pk": self.pk})

    @property
    def metric_key(self) -> str:
        from .services import metric_key_for_entry

        return metric_key_for_entry(self)

    @property
    def metric_label(self) -> str:
        from .services import metric_key_label

        return metric_key_label(self.metric_key)

    @property
    def normalized_unit(self) -> str:
        from .services import normalized_unit_for

        return normalized_unit_for(self.movement.measurement_type)

    @property
    def measurement_type(self) -> str:
        return self.movement.measurement_type

    @property
    def is_public(self) -> bool:
        return self.visibility == self.Visibility.PUBLIC

    def display_value(self, preferred_unit: str = "kg") -> str:
        from .services import format_entry_value

        return format_entry_value(self, preferred_unit)


class PersonalRecord(models.Model):
    """Proyección del mejor resultado por usuario, movimiento y modalidad."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="personal_records",
        verbose_name="usuario",
    )
    movement = models.ForeignKey(
        "movements.Movement",
        on_delete=models.PROTECT,
        related_name="personal_records",
        verbose_name="movimiento",
    )
    metric_key = models.CharField("modalidad", max_length=40)
    performance_entry = models.OneToOneField(
        PerformanceEntry,
        on_delete=models.CASCADE,
        related_name="personal_record",
        verbose_name="resultado que estableció el PR",
    )
    achieved_at = models.DateTimeField("fecha del récord")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "récord personal"
        verbose_name_plural = "récords personales"
        ordering = ["movement__name", "metric_key"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "movement", "metric_key"],
                name="uniq_current_pr_per_metric",
            )
        ]
        indexes = [
            models.Index(fields=["user", "movement"]),
            models.Index(fields=["user", "-achieved_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.movement} · {self.metric_label} · {self.user}"

    @property
    def metric_label(self) -> str:
        from .services import metric_key_label

        return metric_key_label(self.metric_key)

    @property
    def is_public(self) -> bool:
        return self.performance_entry.visibility == PerformanceEntry.Visibility.PUBLIC

    @property
    def measurement_type(self) -> str:
        return self.movement.measurement_type

    def display_value(self, preferred_unit: str = "kg") -> str:
        from .services import display_metric_value

        return display_metric_value(self, preferred_unit)
