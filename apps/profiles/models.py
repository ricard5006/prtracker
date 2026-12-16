from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxLengthValidator, MinLengthValidator, RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.urls import reverse

USERNAME_VALIDATOR = RegexValidator(
    regex=r"^[a-zA-Z0-9_.-]+$",
    message="Usa solo letras, números, puntos, guiones y guiones bajos.",
)

TIMEZONE_CHOICES = [
    ("America/Bogota", "Bogotá · UTC-5"),
    ("America/Mexico_City", "Ciudad de México · UTC-6"),
    ("America/Lima", "Lima · UTC-5"),
    ("America/Santiago", "Santiago · UTC-4/-3"),
    ("America/Argentina/Buenos_Aires", "Buenos Aires · UTC-3"),
    ("America/Sao_Paulo", "São Paulo · UTC-3"),
    ("America/New_York", "Nueva York · UTC-5/-4"),
    ("America/Los_Angeles", "Los Ángeles · UTC-8/-7"),
    ("Europe/Madrid", "Madrid · UTC+1/+2"),
    ("UTC", "UTC"),
]


class ProfileVisibility(models.TextChoices):
    PRIVATE = "PRIVATE", "Privado"
    PUBLIC = "PUBLIC", "Público"


class WeightUnit(models.TextChoices):
    KG = "kg", "Kilogramos (kg)"
    LB = "lb", "Libras (lb)"


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name="usuario",
    )
    username = models.CharField(
        "nombre público",
        max_length=30,
        unique=True,
        validators=[
            MinLengthValidator(3),
            MaxLengthValidator(30),
            USERNAME_VALIDATOR,
        ],
        help_text="Será tu enlace público: /u/tu-nombre",
    )
    display_name = models.CharField("nombre visible", max_length=80, blank=True)
    photo_url = models.URLField("fotografía (URL)", max_length=500, blank=True)
    bio = models.TextField("biografía", max_length=500, blank=True)
    profile_visibility = models.CharField(
        "visibilidad del perfil",
        max_length=10,
        choices=ProfileVisibility.choices,
        default=ProfileVisibility.PRIVATE,
    )
    preferred_weight_unit = models.CharField(
        "unidad de peso preferida",
        max_length=2,
        choices=WeightUnit.choices,
        default=WeightUnit.KG,
    )
    timezone = models.CharField(
        "zona horaria",
        max_length=64,
        choices=TIMEZONE_CHOICES,
        default="America/Bogota",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfiles"
        ordering = ["username"]
        constraints = [
            models.UniqueConstraint(Lower("username"), name="uniq_profile_username_lower")
        ]

    def save(self, *args, **kwargs):
        if self.username:
            self.username = self.username.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"@{self.username}"

    @property
    def is_public(self) -> bool:
        return self.profile_visibility == ProfileVisibility.PUBLIC

    @property
    def name(self) -> str:
        return self.display_name or self.user.full_name

    @property
    def initials(self) -> str:
        source = (self.display_name or self.user.full_name or self.username).strip()
        parts = [part for part in source.replace("_", " ").split() if part]
        if not parts:
            return "PR"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    def get_absolute_url(self) -> str:
        return reverse("public_profile", kwargs={"username": self.username})
