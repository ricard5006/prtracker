from __future__ import annotations

from django import forms
from django.core.exceptions import ValidationError

from .models import UserProfile


class ProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ["username", "display_name", "photo_url", "bio"]
        widgets = {
            "username": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "tu-nombre",
                    "autocomplete": "off",
                }
            ),
            "display_name": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Cómo quieres aparecer"}
            ),
            "photo_url": forms.URLInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "https://...",
                }
            ),
            "bio": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "¿Qué te mueve? Tu box, tus objetivos, tu historia...",
                }
            ),
        }

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip().lower()
        if len(username) < 3:
            raise ValidationError("El nombre público debe tener al menos 3 caracteres.")
        qs = UserProfile.objects.filter(username__iexact=username)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("Ese nombre público ya está en uso.")
        return username


class SettingsForm(forms.Form):
    first_name = forms.CharField(
        label="Nombre",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    last_name = forms.CharField(
        label="Apellido",
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    profile_visibility = forms.ChoiceField(
        label="Visibilidad del perfil",
        choices=UserProfile._meta.get_field("profile_visibility").choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    preferred_weight_unit = forms.ChoiceField(
        label="Unidad de peso",
        choices=UserProfile._meta.get_field("preferred_weight_unit").choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    timezone = forms.ChoiceField(
        label="Zona horaria",
        choices=UserProfile._meta.get_field("timezone").choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, user=None, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.profile = profile
        if user is not None and profile is not None and not self.is_bound:
            self.initial.update(
                {
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "profile_visibility": profile.profile_visibility,
                    "preferred_weight_unit": profile.preferred_weight_unit,
                    "timezone": profile.timezone,
                }
            )

    def save(self):
        self.user.first_name = self.cleaned_data["first_name"].strip()
        self.user.last_name = self.cleaned_data["last_name"].strip()
        self.user.save(update_fields=["first_name", "last_name"])
        self.profile.profile_visibility = self.cleaned_data["profile_visibility"]
        self.profile.preferred_weight_unit = self.cleaned_data["preferred_weight_unit"]
        self.profile.timezone = self.cleaned_data["timezone"]
        self.profile.save(
            update_fields=[
                "profile_visibility",
                "preferred_weight_unit",
                "timezone",
                "updated_at",
            ]
        )
        return self.profile
