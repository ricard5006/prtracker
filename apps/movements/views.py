from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_POST

from .forms import MovementForm
from .models import Movement, MovementCategory, UserMovementPreference


def _catalog_context(user, form: MovementForm) -> dict:
    movements = list(
        Movement.objects.available_for(user)
        .with_archived(user)
        .select_related("category", "owner")
        .order_by("-is_system", "name")
    )
    active = [m for m in movements if not m.is_archived]
    archived = [m for m in movements if m.is_archived]
    return {
        "form": form,
        "open_form": bool(form.errors) or False,
        "system_movements": [m for m in active if m.is_system],
        "my_movements": [
            m for m in active if not m.is_system and m.owner_id == user.id
        ],
        "community_movements": [
            m for m in active if not m.is_system and m.owner_id != user.id
        ],
        "archived_movements": archived,
        "total_active": len(active),
        "total_archived": len(archived),
        "active_nav": "movements",
    }


class MovementListView(LoginRequiredMixin, View):
    template_name = "movements/list.html"

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = MovementForm(owner=request.user)
        context = _catalog_context(request.user, form)
        context["open_form"] = request.GET.get("new") == "1"
        return render(request, self.template_name, context)

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = MovementForm(request.POST, owner=request.user)
        if form.is_valid():
            movement = form.save()
            messages.success(
                request,
                f"Movimiento «{movement.name}» creado. Ya puedes registrar resultados con él.",
            )
            return redirect("movement_list")
        context = _catalog_context(request.user, form)
        context["open_form"] = True
        return render(request, self.template_name, context)


class MovementUpdateView(LoginRequiredMixin, View):
    template_name = "movements/edit.html"

    def _get_movement(self, request):
        return get_object_or_404(
            Movement,
            pk=self.kwargs["pk"],
            owner=request.user,
            is_system=False,
        )

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        movement = self._get_movement(request)
        form = MovementForm(instance=movement, owner=request.user)
        return render(
            request,
            self.template_name,
            {"form": form, "movement": movement, "active_nav": "movements"},
        )

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        movement = self._get_movement(request)
        form = MovementForm(request.POST, instance=movement, owner=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Movimiento «{movement.name}» actualizado.")
            return redirect("movement_list")
        return render(
            request,
            self.template_name,
            {"form": form, "movement": movement, "active_nav": "movements"},
        )


@require_POST
def toggle_archive(request: HttpRequest, pk: int) -> HttpResponse:
    if not request.user.is_authenticated:
        return redirect("account_login")
    movement = get_object_or_404(Movement.objects.available_for(request.user), pk=pk)
    preference, _ = UserMovementPreference.objects.get_or_create(
        user=request.user, movement=movement
    )
    preference.is_archived = not preference.is_archived
    preference.save(update_fields=["is_archived", "updated_at"])
    if preference.is_archived:
        messages.info(
            request,
            f"«{movement.name}» se archivó. Tu historial y tus PRs se conservan.",
        )
    else:
        messages.success(request, f"«{movement.name}» volvió a estar activo.")
    next_url = request.POST.get("next") or reverse("movement_list")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = reverse("movement_list")
    return redirect(next_url)
