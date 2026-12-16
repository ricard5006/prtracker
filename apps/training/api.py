from __future__ import annotations

from datetime import datetime, time, timedelta

from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from .models import TrainingSession
from .serializers import TrainingSessionSerializer


def _parse_date(value: str, field: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValidationError({field: "Usa el formato AAAA-MM-DD."})


class TrainingSessionViewSet(viewsets.ModelViewSet):
    serializer_class = TrainingSessionSerializer

    def get_queryset(self):
        qs = (
            TrainingSession.objects.filter(user=self.request.user)
            .annotate(
                entries_count=Count("entries", distinct=True),
                public_entries_count=Count(
                    "entries",
                    filter=Q(entries__visibility="PUBLIC"),
                    distinct=True,
                ),
            )
            .order_by("-session_date", "-id")
        )
        params = self.request.query_params
        date_from = params.get("date_from")
        date_to = params.get("date_to")
        tz = timezone.get_current_timezone()
        if date_from:
            start = _parse_date(date_from, "date_from")
            qs = qs.filter(
                session_date__gte=datetime.combine(start, time.min, tzinfo=tz)
            )
        if date_to:
            end = _parse_date(date_to, "date_to")
            qs = qs.filter(
                session_date__lt=datetime.combine(
                    end + timedelta(days=1), time.min, tzinfo=tz
                )
            )
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
