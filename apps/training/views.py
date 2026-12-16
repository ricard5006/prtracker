from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.decorators.http import require_POST

from apps.performance.models import PerformanceEntry

from .forms import TrainingSessionForm
from .models import TrainingSession


def _session_queryset(user):
    return (
        TrainingSession.objects.filter(user=user)
        .annotate(
            entry_count=Count("entries", distinct=True),
            public_entry_count=Count(
                "entries",
                filter=Q(entries__visibility=PerformanceEntry.Visibility.PUBLIC),
                distinct=True,
            ),
        )
        .order_by("-session_date", "-id")
    )


class SessionListView(LoginRequiredMixin, View):
    template_name = "sessions/list.html"

    def _context(self, request, form):
        return {
            "form": form,
            "sessions": _session_queryset(request.user),
            "active_nav": "sessions",
        }

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        return render(
            request, self.template_name, self._context(request, TrainingSessionForm())
        )

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = TrainingSessionForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            session.user = request.user
            session.save()
            messages.success(
                request, "Entrenamiento creado. Ya puedes añadir resultados."
            )
            return redirect("session_detail", pk=session.pk)
        return render(request, self.template_name, self._context(request, form))


class SessionDetailView(LoginRequiredMixin, View):
    template_name = "sessions/detail.html"

    def get(self, request: HttpRequest, pk: int, *args, **kwargs) -> HttpResponse:
        session = get_object_or_404(
            TrainingSession.objects.filter(user=request.user), pk=pk
        )
        entries = (
            PerformanceEntry.objects.filter(user=request.user, session=session)
            .select_related(
                "movement",
                "movement__category",
                "personal_record",
            )
            .order_by("-performed_at", "-id")
        )
        return render(
            request,
            self.template_name,
            {
                "session": session,
                "entries": entries,
                "pr_count": entries.filter(personal_record__isnull=False).count(),
                "active_nav": "sessions",
            },
        )


class SessionUpdateView(LoginRequiredMixin, View):
    template_name = "sessions/edit.html"

    def _get_session(self, request):
        return get_object_or_404(
            TrainingSession.objects.filter(user=request.user), pk=self.kwargs["pk"]
        )

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        session = self._get_session(request)
        form = TrainingSessionForm(instance=session)
        return render(
            request,
            self.template_name,
            {"form": form, "session": session, "active_nav": "sessions"},
        )

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        session = self._get_session(request)
        form = TrainingSessionForm(request.POST, instance=session)
        if form.is_valid():
            form.save()
            messages.success(request, "Entrenamiento actualizado.")
            return redirect("session_detail", pk=session.pk)
        return render(
            request,
            self.template_name,
            {"form": form, "session": session, "active_nav": "sessions"},
        )


@require_POST
def delete_session(request: HttpRequest, pk: int) -> HttpResponse:
    if not request.user.is_authenticated:
        return redirect("account_login")
    session = get_object_or_404(
        TrainingSession.objects.filter(user=request.user), pk=pk
    )
    session.delete()
    messages.info(
        request,
        "Entrenamiento eliminado. Sus resultados se conservaron sin sesión asociada.",
    )
    return redirect("session_list")
