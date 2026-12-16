"""Adaptadores de django-allauth para crear el perfil de PR Tracker."""
from __future__ import annotations

from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


class PRTAccountAdapter(DefaultAccountAdapter):
    """La cuenta se identifica por email; no se usa username de Django."""

    def populate_username(self, request, user) -> None:
        # El modelo de usuario no tiene campo username.
        return None


class PRTSocialAccountAdapter(DefaultSocialAccountAdapter):
    def _sync_profile(self, user, sociallogin) -> None:
        from apps.profiles.services import get_or_create_profile

        profile = get_or_create_profile(user)
        extra = sociallogin.account.extra_data or {}
        updates: list[str] = []

        if not profile.photo_url and extra.get("picture"):
            profile.photo_url = extra["picture"]
            updates.append("photo_url")

        if not profile.display_name:
            name = user.get_full_name().strip()
            profile.display_name = name or user.email.split("@")[0]
            updates.append("display_name")

        if updates:
            profile.save(update_fields=updates)

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        # Google a veces envía "name" pero no first_name/last_name.
        if not user.first_name and data.get("name"):
            first, _, last = data["name"].partition(" ")
            user.first_name = first
            user.last_name = last
        return user

    def pre_social_login(self, request, sociallogin) -> None:
        super().pre_social_login(request, sociallogin)
        if sociallogin.user and sociallogin.user.pk:
            self._sync_profile(sociallogin.user, sociallogin)

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form=form)
        self._sync_profile(user, sociallogin)
        return user
