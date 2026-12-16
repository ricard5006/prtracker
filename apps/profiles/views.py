from __future__ import annotations

from collections import OrderedDict

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DetailView, TemplateView, UpdateView

from apps.movements.models import Movement, MovementCategory
from apps.performance.models import PerformanceEntry, PersonalRecord
from apps.performance.services import metric_sort_key
from apps.training.models import TrainingSession

from .forms import ProfileForm, SettingsForm
from .models import ProfileVisibility, UserProfile


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        entries = PerformanceEntry.objects.filter(user=user)
        records = PersonalRecord.objects.filter(user=user).select_related(
            "movement", "movement__category", "performance_entry"
        )
        recent_records = list(records.order_by("-achieved_at", "-updated_at")[:4])
        latest_pr = recent_records[0] if recent_records else None
        recent_entries = list(
            entries.select_related("movement", "movement__category", "session")
            .order_by("-performed_at", "-id")[:6]
        )
        available_movements = (
            Movement.objects.available_for(user)
            .with_archived(user)
            .filter(is_archived=False)
            .select_related("category")
            .order_by("-is_system", "name")
        )
        context.update(
            {
                "latest_pr": latest_pr,
                "recent_records": recent_records,
                "recent_entries": recent_entries,
                "pr_count": records.count(),
                "public_pr_count": records.filter(
                    performance_entry__visibility=PerformanceEntry.Visibility.PUBLIC
                ).count(),
                "entry_count": entries.count(),
                "session_count": TrainingSession.objects.filter(user=user).count(),
                "movement_count": available_movements.count(),
                "available_movements": available_movements[:6],
                "has_entries": entries.exists(),
                "active_nav": "dashboard",
            }
        )
        return context


class RecordListView(LoginRequiredMixin, TemplateView):
    template_name = "records/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        records_qs = PersonalRecord.objects.filter(user=user).select_related(
            "movement", "movement__category", "performance_entry"
        )
        categories = (
            MovementCategory.objects.filter(movements__personal_records__user=user)
            .distinct()
            .order_by("name")
        )
        selected_category = self.request.GET.get("category", "").strip()
        if selected_category:
            records_qs = records_qs.filter(movement__category__slug=selected_category)

        grouped: OrderedDict[int, dict] = OrderedDict()
        records = list(
            records_qs.order_by("movement__name", "movement_id", "metric_key")
        )
        for record in records:
            bucket = grouped.setdefault(
                record.movement_id,
                {"movement": record.movement, "records": []},
            )
            bucket["records"].append(record)
        for bucket in grouped.values():
            bucket["records"].sort(key=lambda r: metric_sort_key(r.metric_key))

        context.update(
            {
                "record_groups": list(grouped.values()),
                "total_records": len(records),
                "categories": categories,
                "selected_category": selected_category,
                "active_nav": "records",
            }
        )
        return context


class ProfileView(LoginRequiredMixin, UpdateView):
    template_name = "profiles/profile.html"
    form_class = ProfileForm

    def get_object(self, queryset=None):
        return self.request.user.profile

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = self.object
        user = self.request.user
        records = PersonalRecord.objects.filter(user=user)
        context.update(
            {
                "profile": profile,
                "public_url": self.request.build_absolute_uri(profile.get_absolute_url()),
                "pr_count": records.count(),
                "public_pr_count": records.filter(
                    performance_entry__visibility=PerformanceEntry.Visibility.PUBLIC
                ).count(),
                "entry_count": PerformanceEntry.objects.filter(user=user).count(),
                "active_nav": "profile",
            }
        )
        return context

    def form_valid(self, form):
        messages.success(self.request, "Perfil actualizado correctamente.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("profile")


class SettingsView(LoginRequiredMixin, View):
    template_name = "profiles/settings.html"

    def _context(self, form):
        user = self.request.user
        return {
            "form": form,
            "profile": user.profile,
            "social_accounts": list(user.socialaccount_set.all()),
            "active_nav": "settings",
        }

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = SettingsForm(user=request.user, profile=request.user.profile)
        return render(request, self.template_name, self._context(form))

    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        form = SettingsForm(
            request.POST, user=request.user, profile=request.user.profile
        )
        if form.is_valid():
            form.save()
            messages.success(request, "Configuración guardada.")
            return redirect("settings")
        return render(request, self.template_name, self._context(form))


class PublicProfileView(DetailView):
    template_name = "profiles/public.html"
    context_object_name = "profile"

    def get_object(self, queryset=None):
        profile = get_object_or_404(
            UserProfile.objects.select_related("user"),
            username__iexact=self.kwargs["username"],
        )
        is_owner = (
            self.request.user.is_authenticated
            and self.request.user.pk == profile.user_id
        )
        if not profile.is_public and not is_owner:
            from django.http import Http404

            raise Http404("Perfil no disponible")
        return profile

    def get(self, request, *args, **kwargs):
        try:
            self.object = self.get_object()
        except Exception as exc:
            from django.http import Http404

            if isinstance(exc, Http404):
                return render(
                    request,
                    "profiles/public_private.html",
                    {"active_nav": ""},
                    status=404,
                )
            raise
        context = self.get_context_data(object=self.object)
        return self.render_to_response(context)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        profile = self.object
        public_records = list(
            PersonalRecord.objects.filter(
                user=profile.user,
                performance_entry__visibility=PerformanceEntry.Visibility.PUBLIC,
            )
            .select_related("movement", "movement__category", "performance_entry")
            .order_by("movement__name", "movement_id", "metric_key")
        )
        grouped: OrderedDict[int, dict] = OrderedDict()
        for record in public_records:
            bucket = grouped.setdefault(
                record.movement_id,
                {"movement": record.movement, "records": []},
            )
            bucket["records"].append(record)
        for bucket in grouped.values():
            bucket["records"].sort(key=lambda r: metric_sort_key(r.metric_key))

        is_owner = (
            self.request.user.is_authenticated
            and self.request.user.pk == profile.user_id
        )
        context.update(
            {
                "public_records": public_records,
                "record_groups": list(grouped.values()),
                "is_owner": is_owner,
                "is_owner_preview": is_owner and not profile.is_public,
                "preferred_unit": profile.preferred_weight_unit,
                "public_url": self.request.build_absolute_uri(profile.get_absolute_url()),
            }
        )
        return context
