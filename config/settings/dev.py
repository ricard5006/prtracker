"""Entorno de desarrollo local.

Por defecto usa SQLite para que el proyecto arranque sin instalar PostgreSQL.
Si defines DATABASE_URL en .env, se usará esa base de datos (PostgreSQL incluido).
"""
from .base import *  # noqa: F401,F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# En desarrollo el acceso demo está disponible por defecto; puede desactivarse
# con ENABLE_DEV_LOGIN=False en el .env. En producción siempre es False.
ENABLE_DEV_LOGIN = env_bool("ENABLE_DEV_LOGIN", True)
