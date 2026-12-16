from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.db import connection
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST


def landing(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "landing.html")


def health(request: HttpRequest) -> HttpResponse:
    """Comprobación de salud para balanceadores y monitoreo (incluye la BD)."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse(
            {"status": "error", "database": "unavailable"}, status=503
        )
    return JsonResponse({"status": "ok", "database": "ok"})


@require_POST
def dev_login(request: HttpRequest) -> HttpResponse:
    """Acceso de demostración, disponible únicamente en desarrollo."""
    if not (settings.DEBUG and settings.ENABLE_DEV_LOGIN):
        return redirect("account_login")

    User = get_user_model()
    user = User.objects.filter(email__iexact="demo@prtracker.local").first()
    if user is None:
        user = User.objects.create_user(
            email="demo@prtracker.local",
            password=None,
            first_name="Dani",
            last_name="Rojas",
            is_active=True,
        )
        messages.info(
            request,
            "Cuenta demo creada. Ejecuta `python manage.py seed_demo` para cargar historial de ejemplo.",
        )

    login(
        request,
        user,
        backend="django.contrib.auth.backends.ModelBackend",
    )
    messages.success(request, "Sesión de demostración iniciada.")
    next_url = request.POST.get("next") or reverse("dashboard")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = reverse("dashboard")
    return redirect(next_url)
