from __future__ import annotations

import re
import unicodedata

from django.db import IntegrityError, transaction

from .models import UserProfile


def _clean_candidate(value: str, max_length: int = 24) -> str:
    value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9_.-]+", "", value).strip("._-").lower()
    return value[:max_length]


def username_from_email(email: str) -> str:
    local = (email or "").split("@")[0]
    base = _clean_candidate(local) or "atleta"
    if len(base) < 3:
        base = f"{base}pr"
    return base[:24]


def get_or_create_profile(user) -> UserProfile:
    """Obtiene o crea el perfil público de un usuario de forma segura."""
    try:
        return user.profile
    except UserProfile.DoesNotExist:
        pass

    base = username_from_email(user.email)
    display_name = user.get_full_name().strip() or user.email.split("@")[0]
    for attempt in range(50):
        suffix = "" if attempt == 0 else str(attempt + 1)
        username = f"{base[: 30 - len(suffix)]}{suffix}"
        try:
            with transaction.atomic():
                profile = UserProfile.objects.create(
                    user=user,
                    username=username,
                    display_name=display_name,
                )
            return profile
        except IntegrityError:
            # Puede existir el perfil (carrera) o el username ya estar tomado.
            try:
                return UserProfile.objects.get(user=user)
            except UserProfile.DoesNotExist:
                continue
    raise IntegrityError("No se pudo generar un nombre público único para el perfil.")
