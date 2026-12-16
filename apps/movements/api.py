from __future__ import annotations

from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from .models import Movement
from .serializers import MovementSerializer


class MovementViewSet(viewsets.ModelViewSet):
    serializer_class = MovementSerializer

    def get_queryset(self):
        user = self.request.user
        qs = (
            Movement.objects.available_for(user)
            .with_archived(user)
            .select_related("category", "owner")
        )
        if self.action in {"update", "partial_update", "destroy"}:
            return qs.filter(owner=user, is_system=False)

        params = self.request.query_params
        if self.action == "list" and params.get("include_archived", "").lower() not in {
            "1",
            "true",
            "yes",
        }:
            qs = qs.filter(is_archived=False)

        category = params.get("category")
        if category:
            if category.isdigit():
                qs = qs.filter(category_id=int(category))
            else:
                qs = qs.filter(category__slug=category)
        measurement_type = params.get("measurement_type")
        if measurement_type:
            qs = qs.filter(measurement_type=measurement_type)
        search = params.get("search")
        if search:
            qs = qs.filter(name__icontains=search.strip())
        if params.get("mine", "").lower() in {"1", "true", "yes"}:
            qs = qs.filter(owner=user, is_system=False)
        if params.get("system", "").lower() in {"1", "true", "yes"}:
            qs = qs.filter(is_system=True)
        return qs

    def perform_destroy(self, instance):
        if instance.has_entries:
            raise ValidationError(
                {
                    "detail": "Este movimiento tiene resultados registrados. Archívalo en lugar de eliminarlo."
                }
            )
        instance.delete()
