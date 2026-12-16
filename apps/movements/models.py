from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import BooleanField, Exists, OuterRef, Q, Value
from django.db.models.functions import Lower
from django.utils.text import slugify


class MeasurementType(models.TextChoices):
    LOAD = "LOAD", "Peso"
    REPS = "REPS", "Repeticiones"
    TIME = "TIME", "Tiempo"
    DISTANCE = "DISTANCE", "Distancia"
    ROUNDS = "ROUNDS", "Rondas"
    CALORIES = "CALORIES", "Calorías"


UNIT_OPTIONS: dict[str, list[tuple[str, str]]] = {
    MeasurementType.LOAD: [("kg", "kg"), ("lb", "lb")],
    MeasurementType.REPS: [("reps", "reps")],
    MeasurementType.TIME: [("s", "segundos"), ("min", "minutos")],
    MeasurementType.DISTANCE: [("m", "metros"), ("km", "kilómetros")],
    MeasurementType.ROUNDS: [("rounds", "rondas")],
    MeasurementType.CALORIES: [("cal", "calorías"), ("kcal", "kcal")],
}

DEFAULT_UNIT: dict[str, str] = {
    MeasurementType.LOAD: "kg",
    MeasurementType.REPS: "reps",
    MeasurementType.TIME: "s",
    MeasurementType.DISTANCE: "m",
    MeasurementType.ROUNDS: "rounds",
    MeasurementType.CALORIES: "cal",
}

MEASUREMENT_HINTS = {
    MeasurementType.LOAD: "Registra el peso de la barra. El PR se separa por número de repeticiones (1RM, 3RM, 5RM...).",
    MeasurementType.REPS: "Registra el total de repeticiones. Las series sin interrupción compiten por separado.",
    MeasurementType.TIME: "Registra el tiempo. En este tipo de movimiento, menos es mejor.",
    MeasurementType.DISTANCE: "Registra la distancia recorrida. Más distancia es mejor.",
    MeasurementType.ROUNDS: "Registra la cantidad de rondas completadas.",
    MeasurementType.CALORIES: "Registra las calorías acumuladas en el monitor.",
}


class MovementCategory(models.Model):
    name = models.CharField("nombre", max_length=80, unique=True)
    slug = models.SlugField("slug", max_length=90, unique=True)
    description = models.TextField("descripción", blank=True)
    sort_order = models.PositiveSmallIntegerField("orden", default=0)

    class Meta:
        verbose_name = "categoría de movimiento"
        verbose_name_plural = "categorías de movimientos"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class MovementQuerySet(models.QuerySet):
    def available_for(self, user):
        """Movimientos base activos + propios + compartidos por otros."""
        qs = self.filter(is_active=True)
        if user is not None and user.is_authenticated:
            qs = qs.filter(
                Q(is_system=True) | Q(owner=user) | Q(is_shared=True)
            )
        else:
            qs = qs.filter(is_system=True)
        return qs

    def with_archived(self, user):
        if user is not None and user.is_authenticated:
            archived = UserMovementPreference.objects.filter(
                user=user, movement=OuterRef("pk"), is_archived=True
            )
            return self.annotate(is_archived=Exists(archived))
        return self.annotate(
            is_archived=Value(False, output_field=BooleanField())
        )


class Movement(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="custom_movements",
        verbose_name="propietario",
        help_text="Vacío para movimientos de la biblioteca base.",
    )
    name = models.CharField("nombre", max_length=80)
    slug = models.SlugField("slug", max_length=120, unique=True)
    category = models.ForeignKey(
        MovementCategory,
        on_delete=models.PROTECT,
        related_name="movements",
        verbose_name="categoría",
    )
    measurement_type = models.CharField(
        "tipo de medición",
        max_length=12,
        choices=MeasurementType.choices,
        default=MeasurementType.LOAD,
    )
    description = models.TextField("descripción", blank=True)
    is_system = models.BooleanField("es de la biblioteca base", default=False)
    is_active = models.BooleanField("activo", default=True)
    is_shared = models.BooleanField(
        "compartido con otros usuarios",
        default=False,
        help_text="Otros usuarios podrán verlo y usarlo, pero no editarlo.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MovementQuerySet.as_manager()

    class Meta:
        verbose_name = "movimiento"
        verbose_name_plural = "movimientos"
        ordering = ["-is_system", "name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "owner",
                condition=Q(owner__isnull=False),
                name="uniq_custom_movement_name_owner",
            ),
            models.UniqueConstraint(
                Lower("name"),
                condition=Q(owner__isnull=True),
                name="uniq_system_movement_name",
            ),
        ]
        indexes = [
            models.Index(fields=["owner", "is_active"]),
            models.Index(fields=["category", "measurement_type"]),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "movimiento"
            candidate = base
            suffix = 1
            qs = Movement.objects.exclude(pk=self.pk)
            while qs.filter(slug=candidate).exists():
                suffix += 1
                candidate = f"{base}-{suffix}"
            self.slug = candidate[:120]
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.pk:
            previous = Movement.objects.filter(pk=self.pk).only("measurement_type").first()
            if (
                previous
                and previous.measurement_type != self.measurement_type
                and self.performance_entries.exists()
            ):
                raise ValidationError(
                    {
                        "measurement_type": "No puedes cambiar el tipo de medición de un movimiento que ya tiene registros."
                    }
                )

    @property
    def measurement_label(self) -> str:
        return self.get_measurement_type_display()

    @property
    def unit_choices(self):
        return UNIT_OPTIONS.get(self.measurement_type, [])

    @property
    def default_unit(self) -> str:
        return DEFAULT_UNIT.get(self.measurement_type, "")

    @property
    def measurement_hint(self) -> str:
        return MEASUREMENT_HINTS.get(self.measurement_type, "")

    @property
    def has_entries(self) -> bool:
        return self.performance_entries.exists()

    def is_archived_for(self, user) -> bool:
        if not user.is_authenticated:
            return False
        return UserMovementPreference.objects.filter(
            user=user, movement=self, is_archived=True
        ).exists()


class UserMovementPreference(models.Model):
    """Preferencias por usuario sobre un movimiento (por ejemplo, archivarlo)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="movement_preferences",
    )
    movement = models.ForeignKey(
        Movement,
        on_delete=models.CASCADE,
        related_name="user_preferences",
    )
    is_archived = models.BooleanField("archivado", default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "preferencia de movimiento"
        verbose_name_plural = "preferencias de movimientos"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "movement"], name="uniq_user_movement_preference"
            )
        ]

    def __str__(self) -> str:
        return f"{self.user} · {self.movement}"
