from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import UserProfile


class UserProfileSerializer(serializers.ModelSerializer):
    initials = serializers.CharField(read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            "username",
            "display_name",
            "photo_url",
            "bio",
            "profile_visibility",
            "preferred_weight_unit",
            "timezone",
            "initials",
            "created_at",
        ]
        read_only_fields = ["initials", "created_at"]


class MeSerializer(serializers.ModelSerializer):
    """Representación del usuario autenticado (GET /api/v1/me/)."""

    profile = UserProfileSerializer(read_only=True)
    full_name = serializers.CharField(read_only=True)

    class Meta:
        from django.contrib.auth import get_user_model

        model = get_user_model()
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "date_joined",
            "profile",
        ]
        read_only_fields = fields


class MeUpdateSerializer(serializers.Serializer):
    """Actualización parcial y plana del usuario y su perfil."""

    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    username = serializers.CharField(max_length=30, required=False)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    photo_url = serializers.URLField(max_length=500, required=False, allow_blank=True)
    bio = serializers.CharField(max_length=500, required=False, allow_blank=True)
    profile_visibility = serializers.ChoiceField(
        choices=UserProfile._meta.get_field("profile_visibility").choices,
        required=False,
    )
    preferred_weight_unit = serializers.ChoiceField(
        choices=UserProfile._meta.get_field("preferred_weight_unit").choices,
        required=False,
    )
    timezone = serializers.ChoiceField(
        choices=UserProfile._meta.get_field("timezone").choices, required=False
    )

    PROFILE_FIELDS = (
        "username",
        "display_name",
        "photo_url",
        "bio",
        "profile_visibility",
        "preferred_weight_unit",
        "timezone",
    )

    def validate_username(self, value):
        username = (value or "").strip().lower()
        if len(username) < 3:
            raise serializers.ValidationError("Debe tener al menos 3 caracteres.")
        qs = UserProfile.objects.filter(username__iexact=username).exclude(
            pk=self.instance.profile.pk
        )
        if qs.exists():
            raise serializers.ValidationError("Ese nombre público ya está en uso.")
        return username

    def update(self, instance, validated_data):
        user_fields = ["first_name", "last_name"]
        for field in user_fields:
            if field in validated_data:
                setattr(instance, field, validated_data[field].strip())
        if any(field in validated_data for field in user_fields):
            instance.save(update_fields=user_fields)

        profile = instance.profile
        changed = []
        for field in self.PROFILE_FIELDS:
            if field in validated_data:
                setattr(profile, field, validated_data[field])
                changed.append(field)
        if changed:
            try:
                profile.full_clean(exclude=["user"])
            except DjangoValidationError as exc:
                raise serializers.ValidationError(
                    getattr(exc, "message_dict", {"detail": exc.messages})
                )
            profile.save(update_fields=changed + ["updated_at"])
        return instance


class PublicProfileSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)
    member_since = serializers.DateTimeField(source="user.date_joined", read_only=True)
    public_pr_count = serializers.SerializerMethodField()
    is_public = serializers.BooleanField(read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            "username",
            "display_name",
            "name",
            "initials",
            "photo_url",
            "bio",
            "preferred_weight_unit",
            "member_since",
            "public_pr_count",
            "is_public",
        ]

    def get_public_pr_count(self, obj) -> int:
        return obj.user.personal_records.filter(
            performance_entry__visibility="PUBLIC"
        ).count()
