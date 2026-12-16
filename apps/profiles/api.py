from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny

from apps.performance.models import PersonalRecord
from apps.performance.serializers import PersonalRecordSerializer

from .models import ProfileVisibility, UserProfile
from .serializers import PublicProfileSerializer


def _public_profile_or_404(username: str) -> UserProfile:
    return get_object_or_404(
        UserProfile.objects.select_related("user"),
        username__iexact=username,
        profile_visibility=ProfileVisibility.PUBLIC,
    )


class PublicProfileView(RetrieveAPIView):
    serializer_class = PublicProfileSerializer
    permission_classes = [AllowAny]

    def get_object(self):
        return _public_profile_or_404(self.kwargs["username"])


class PublicRecordListView(ListAPIView):
    serializer_class = PersonalRecordSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        profile = _public_profile_or_404(self.kwargs["username"])
        self.public_profile = profile
        qs = (
            PersonalRecord.objects.filter(
                user=profile.user,
                performance_entry__visibility="PUBLIC",
            )
            .select_related("movement", "movement__category", "performance_entry")
            .order_by("-achieved_at", "movement__name")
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
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        profile = getattr(self, "public_profile", None)
        if profile is None:
            profile = _public_profile_or_404(self.kwargs["username"])
        context["preferred_unit"] = profile.preferred_weight_unit
        return context
