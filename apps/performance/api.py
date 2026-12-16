from __future__ import annotations

from datetime import datetime, time, timedelta

from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from .models import PerformanceEntry, PersonalRecord
from .serializers import PerformanceEntrySerializer, PersonalRecordSerializer


def _parse_date(value: str, field: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValidationError({field: "Usa el formato AAAA-MM-DD."})


def _apply_date_filters(qs, params, field_name: str):
    tz = timezone.get_current_timezone()
    date_from = params.get("date_from")
    date_to = params.get("date_to")
    if date_from:
        start = _parse_date(date_from, "date_from")
        qs = qs.filter(
            **{
                f"{field_name}__gte": datetime.combine(
                    start, time.min, tzinfo=tz
                )
            }
        )
    if date_to:
        end = _parse_date(date_to, "date_to")
        qs = qs.filter(
            **{
                f"{field_name}__lt": datetime.combine(
                    end + timedelta(days=1), time.min, tzinfo=tz
                )
            }
        )
    return qs


class PerformanceEntryViewSet(viewsets.ModelViewSet):
    serializer_class = PerformanceEntrySerializer
    ORDERING_FIELDS = {
        "performed_at",
        "-performed_at",
        "created_at",
        "-created_at",
        "normalized_value",
        "-normalized_value",
    }

    def get_queryset(self):
        qs = (
            PerformanceEntry.objects.filter(user=self.request.user)
            .select_related("movement", "movement__category", "session")
            .annotate(
                is_current_pr=Exists(
                    PersonalRecord.objects.filter(performance_entry=OuterRef("pk"))
                )
            )
        )
        params = self.request.query_params
        movement = params.get("movement")
        if movement:
            if movement.isdigit():
                qs = qs.filter(movement_id=int(movement))
            else:
                qs = qs.filter(movement__slug=movement)
        category = params.get("category")
        if category:
            if category.isdigit():
                qs = qs.filter(movement__category_id=int(category))
            else:
                qs = qs.filter(movement__category__slug=category)
        session = params.get("session")
        if session:
            if session.isdigit():
                qs = qs.filter(session_id=int(session))
        visibility = params.get("visibility")
        if visibility in {
            PerformanceEntry.Visibility.PUBLIC,
            PerformanceEntry.Visibility.PRIVATE,
        }:
            qs = qs.filter(visibility=visibility)
        search = params.get("search")
        if search:
            term = search.strip()
            qs = qs.filter(
                Q(movement__name__icontains=term) | Q(notes__icontains=term)
            )
        qs = _apply_date_filters(qs, params, "performed_at")
        ordering = params.get("ordering", "-performed_at")
        if ordering not in self.ORDERING_FIELDS:
            ordering = "-performed_at"
        return qs.order_by(ordering, "-id")

    def perform_destroy(self, instance):
        instance.delete()


class PersonalRecordViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PersonalRecordSerializer

    def get_queryset(self):
        qs = PersonalRecord.objects.filter(user=self.request.user).select_related(
            "movement", "movement__category", "performance_entry"
        )
        params = self.request.query_params
        movement = params.get("movement")
        if movement:
            if movement.isdigit():
                qs = qs.filter(movement_id=int(movement))
            else:
                qs = qs.filter(movement__slug=movement)
        category = params.get("category")
        if category:
            if category.isdigit():
                qs = qs.filter(movement__category_id=int(category))
            else:
                qs = qs.filter(movement__category__slug=category)
        metric_key = params.get("metric_key")
        if metric_key:
            qs = qs.filter(metric_key=metric_key)
        visibility = params.get("visibility")
        if visibility in {
            PerformanceEntry.Visibility.PUBLIC,
            PerformanceEntry.Visibility.PRIVATE,
        }:
            qs = qs.filter(performance_entry__visibility=visibility)
        qs = _apply_date_filters(qs, params, "achieved_at")
        ordering = params.get("ordering", "-achieved_at")
        allowed = {
            "achieved_at",
            "-achieved_at",
            "movement__name",
            "-movement__name",
            "metric_key",
            "-metric_key",
        }
        if ordering not in allowed:
            ordering = "-achieved_at"
        return qs.order_by(ordering, "movement__name", "metric_key")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["preferred_unit"] = self.request.user.profile.preferred_weight_unit
        return context
