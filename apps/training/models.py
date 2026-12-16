from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone


class TrainingSession(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="training_sessions",
        verbose_name="usuario",
    )
    session_date = models.DateTimeField("fecha", default=timezone.now)
    title = models.CharField("título", max_length=120, blank=True)
    notes = models.TextField("notas", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "entrenamiento"
        verbose_name_plural = "entrenamientos"
        ordering = ["-session_date", "-id"]
        indexes = [
            models.Index(fields=["user", "-session_date"]),
        ]

    def __str__(self) -> str:
        label = self.title or "Entrenamiento"
        return f"{label} · {self.session_date:%d/%m/%Y}"

    @property
    def display_title(self) -> str:
        return self.title or "Entrenamiento sin título"
