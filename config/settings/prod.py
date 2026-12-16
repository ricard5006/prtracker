"""Entorno de producción (VPS con Gunicorn + Nginx + PostgreSQL)."""
from __future__ import annotations

import os
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

DEBUG = False

if SECRET_KEY == "dev-only-insecure-secret-key-change-me":
    raise ImproperlyConfigured("Define DJANGO_SECRET_KEY en producción.")

if not os.getenv("DJANGO_ALLOWED_HOSTS"):
    raise ImproperlyConfigured("Define DJANGO_ALLOWED_HOSTS en producción.")

if not DATABASE_URL or urlparse(DATABASE_URL).scheme.lower() not in {
    "postgres",
    "postgresql",
}:
    raise ImproperlyConfigured(
        "Define DATABASE_URL con PostgreSQL en producción (postgresql://...). "
        "No se permite SQLite ni otros motores en prod."
    )

if not GOOGLE_OAUTH_ENABLED:
    raise ImproperlyConfigured(
        "Configura GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET para el inicio de sesión."
    )

ENABLE_DEV_LOGIN = False

# HTTPS y cookies seguras (Nginx termina TLS y envía X-Forwarded-Proto).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# Archivos estáticos con hash y compresión (requiere collectstatic).
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
