from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.decorators.http import require_POST

from apps.movements.models import UNIT_OPTIONS, MeasurementType, Movement
from apps.training.models import TrainingSession

from .forms import PerformanceEntryForm, movements_for_entries
from .models import PerformanceEntry, PersonalRecord
from .services import (
    chart_point,
    entries_for_metric,
    is_lower_better,
    metric_key_for_entry,
    metric_key_label,
    metric_sort_key,
    percent_improvement,
)


def _movement_config(movements, preferred_unit: str) -> list[dict]:
    config = []
    for movement in movements:
        default_unit = movement.default_unit
        if movement.measurement_type == MeasurementType.LOAD:
            default_unit = preferred_unit
        config.append(
            {
                "id": movement.id,
                "name": movement.name,
                "measurementType": movement.measurement_type,
                "measurementLabel": movement.measurement_label,
                "units": [
                    {"value": code, "label": label}
                    for code, label in UNIT_OPTIONS.get(movement.measurement_type, [])
                ],
                "defaultUnit": default_unit,
                "hint": movement.measurement_hint,
            }
        )
    return config


def _safe_next(request: HttpRequest, fallback: str) -> str:
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return next_url
    return fallback


def _announce_result(request: HttpRequest, entry: PerformanceEntry) -> None:
    user = request.user
    preferred = user.profile.preferred_weight_unit
    pr = (
        PersonalRecord.objects.filter(
            user=user, movement=entry.movement, metric_key=entry.metric_key
        )
        .select_related("performance_entry")
        .first()
    )
    if pr is not None and pr.performance_entry_id == entry.id:
        messages.success(
            request,
            f"¡Nuevo PR en {entry.movement.name}! "
            f"{pr.display_value(preferred)} · {metric_key_label(entry.metric_key)}.",
        )
    else:
        current = pr.display_value(preferred) if pr else "sin PR todavía"
        messages.success(
            request,
            f"Resultado guardado: {entry.display_value(preferred)} en {entry.movement.name}. "
            f"Tu PR vigente en {metric_key_label(entry.metric_key)} es {current}.",
        )


def _log_url(entry: PerformanceEntry) -> str:
    url = reverse("log_entry") + f"?movement={entry.movement_id}"
    if entry.session_id:
        url += f"&session={entry.session_id}"
    return url


class LogEntryView(LoginRequiredMixin, View):
    template_name = "performance/log.html"

    def _context(self, request, form, movements, open_form=True):
        preferred = request.user.profile.preferred_weight_unit
        recent_entries = (
            PerformanceEntry.objects.filter(user=request.user)
            .select_related("movement", "personal_record")
            .order_by("-performed_at", "-id")[:5]
        )
        return {
            "form": form,
            "movements": movements,
            "movement_config": _movement_config(movements, preferred),
            "recent_entries": recent_entries,
            "preferred_unit": preferred,
            "no_movements": not movements,
            "active_nav": "log",
        }

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        movements = list(movements_for_entries(request.user))
        initial: dict = {}
        movement_param = request.GET.get("movement")
        if movement_param:
            try:
                movement_id = int(movement_param)
            except ValueError:
                movement_id = None
            if movement_id and any(m.id == movement_id for m in movements):
                initial["movement"] = movement_id

        session_param = request.GET.get("session")
        if session_param:
            try:
                session_id = int(session_param)
            except ValueError:
                session_id = None
            if session_id:
                session = TrainingSession.objects.filter(
                    pk=session_id, user=request.user
                ).first()
                if session:
                    initial["session"] = session

        form = PerformanceEntryForm(user=request.user, initial=initial)
        return render(
            request,
            self.template_name,
            self._context(request, form, movements),
        )

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        movements = list(movements_for_entries(request.user))
        form = PerformanceEntryForm(request.POST, user=request.user)
        if form.is_valid():
            entry = form.save()
            _announce_result(request, entry)
            return redirect(_log_url(entry))
        return render(
            request,
            self.template_name,
            self._context(request, form, movements),
        )


class EntryUpdateView(LoginRequiredMixin, View):
    template_name = "performance/edit.html"

    def _get_entry(self, request):
        return get_object_or_404(
            PerformanceEntry.objects.filter(user=request.user).select_related(
                "movement"
            ),
            pk=self.kwargs["pk"],
        )

    def _context(self, request, form, entry):
        preferred = request.user.profile.preferred_weight_unit
        movements = list(
            movements_for_entries(request.user, include_movement_id=entry.movement_id)
        )
        return {
            "form": form,
            "entry": entry,
            "movements": movements,
            "movement_config": _movement_config(movements, preferred),
            "preferred_unit": preferred,
            "active_nav": "log",
            "next": _safe_next(request, ""),
        }

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        entry = self._get_entry(request)
        form = PerformanceEntryForm(instance=entry, user=request.user)
        return render(
            request, self.template_name, self._context(request, form, entry)
        )

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        entry = self._get_entry(request)
        form = PerformanceEntryForm(request.POST, instance=entry, user=request.user)
        if form.is_valid():
            entry = form.save()
            _announce_result(request, entry)
            return redirect(_safe_next(request, _log_url(entry)))
        return render(
            request, self.template_name, self._context(request, form, entry)
        )


@require_POST
def delete_entry(request: HttpRequest, pk: int) -> HttpResponse:
    if not request.user.is_authenticated:
        return redirect("account_login")
    entry = get_object_or_404(
        PerformanceEntry.objects.filter(user=request.user), pk=pk
    )
    entry.delete()
    messages.info(
        request,
        "Resultado eliminado. Los récords personales se recalcularon automáticamente.",
    )
    return redirect(_safe_next(request, reverse("history")))


class HistoryView(LoginRequiredMixin, View):
    template_name = "performance/history.html"

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        user = request.user
        movements = list(
            Movement.objects.filter(performance_entries__user=user)
            .distinct()
            .order_by("name")
        )
        selected_movement = None
        movement_param = request.GET.get("movement")
        if movement_param:
            try:
                movement_id = int(movement_param)
            except ValueError:
                movement_id = None
            selected_movement = next(
                (m for m in movements if m.id == movement_id), None
            )

        entries = (
            PerformanceEntry.objects.filter(user=user)
            .select_related(
                "movement", "movement__category", "session", "personal_record"
            )
            .order_by("-performed_at", "-id")
        )
        if selected_movement:
            entries = entries.filter(movement=selected_movement)

        paginator = Paginator(entries, 20)
        page_obj = paginator.get_page(request.GET.get("page"))
        return render(
            request,
            self.template_name,
            {
                "page_obj": page_obj,
                "entries": page_obj.object_list,
                "movements": movements,
                "selected_movement": selected_movement,
                "total_count": paginator.count,
                "preferred_unit": user.profile.preferred_weight_unit,
                "active_nav": "history",
            },
        )


class StatsView(LoginRequiredMixin, View):
    template_name = "performance/stats.html"

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        user = request.user
        movements = list(
            Movement.objects.filter(performance_entries__user=user)
            .distinct()
            .order_by("name")
        )
        base_context = {
            "movements": movements,
            "preferred_unit": user.profile.preferred_weight_unit,
            "active_nav": "stats",
        }
        if not movements:
            return render(request, self.template_name, base_context)

        selected_movement = movements[0]
        try:
            movement_id = int(request.GET.get("movement", ""))
        except ValueError:
            movement_id = None
        if movement_id:
            selected_movement = next(
                (m for m in movements if m.id == movement_id), movements[0]
            )

        all_entries = list(
            PerformanceEntry.objects.filter(user=user, movement=selected_movement)
            .select_related("movement", "movement__category", "session")
            .order_by("-performed_at", "-id")
        )
        keys = sorted(
            {metric_key_for_entry(entry) for entry in all_entries},
            key=metric_sort_key,
        )
        selected_metric = keys[0]
        metric_param = request.GET.get("metric", "")
        if metric_param in keys:
            selected_metric = metric_param

        entries = [
            entry for entry in all_entries if metric_key_for_entry(entry) == selected_metric
        ]
        series = list(reversed(entries))  # cronológico ascendente
        points = [chart_point(entry, user.profile.preferred_weight_unit) for entry in series]
        labels = [
            formats.date_format(timezone.localtime(entry.performed_at), "j M Y")
            for entry in series
        ]
        unit = points[0][1] if points else ""
        chart_data = {
            "labels": labels,
            "values": [p[0] for p in points],
            "unit": unit,
            "movement": selected_movement.name,
            "metric": metric_key_label(selected_metric),
            "lowerIsBetter": is_lower_better(selected_movement.measurement_type),
        }

        pr = (
            PersonalRecord.objects.filter(
                user=user, movement=selected_movement, metric_key=selected_metric
            )
            .select_related("performance_entry")
            .first()
        )
        improvement = None
        if len(points) >= 2:
            improvement = percent_improvement(
                points[0][0],
                points[-1][0],
                lower_is_better=is_lower_better(selected_movement.measurement_type),
            )

        context = {
            **base_context,
            "selected_movement": selected_movement,
            "metric_keys": [
                {"key": key, "label": metric_key_label(key)} for key in keys
            ],
            "selected_metric": selected_metric,
            "selected_metric_label": metric_key_label(selected_metric),
            "entries": entries,
            "series_count": len(series),
            "first_entry": series[0] if series else None,
            "last_entry": series[-1] if series else None,
            "best_pr": pr,
            "improvement": improvement,
            "chart_data": chart_data,
            "has_data": bool(series),
        }
        return render(request, self.template_name, context)
