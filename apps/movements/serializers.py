from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Movement, MovementCategory, UserMovementPreference


class MovementCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MovementCategory
        fields = ["id", "name", "slug", "description"]


class MovementSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    measurement_type_display = serializers.CharField(
        source="get_measurement_type_display", read_only=True
    )
    owner_username = serializers.SerializerMethodField()
    is_archived = serializers.BooleanField(required=False, default=False)
    has_entries = serializers.BooleanField(read_only=True)

    class Meta:
        model = Movement
        fields = [
            "id",
            "name",
            "slug",
            "category",
            "category_name",
            "category_slug",
            "measurement_type",
            "measurement_type_display",
            "description",
            "is_system",
            "is_shared",
            "is_active",
            "is_archived",
            "has_entries",
            "owner",
            "owner_username",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "slug",
            "is_system",
            "is_active",
            "owner",
            "owner_username",
            "has_entries",
            "created_at",
            "updated_at",
        ]

    def get_owner_username(self, obj):
        return obj.owner.profile.username if obj.owner_id else None

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        archived = getattr(instance, "is_archived", None)
        if archived is None:
            archived = (
                instance.is_archived_for(request.user)
                if request is not None and request.user.is_authenticated
                else False
            )
        data["is_archived"] = bool(archived)
        return data

    def validate_name(self, value):
        name = (value or "").strip()
        if len(name) < 2:
            raise serializers.ValidationError("El nombre debe tener al menos 2 caracteres.")
        request = self.context["request"]
        qs = Movement.objects.filter(owner=request.user, name__iexact=name)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya tienes un movimiento con ese nombre.")
        return name

    def validate(self, attrs):
        if self.instance is not None and not self.instance.is_system:
            new_type = attrs.get("measurement_type", self.instance.measurement_type)
            if new_type != self.instance.measurement_type and self.instance.has_entries:
                raise serializers.ValidationError(
                    {
                        "measurement_type": "No puedes cambiar el tipo de medición de un movimiento con registros."
                    }
                )
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        archived = validated_data.pop("is_archived", False)
        movement = Movement(owner=request.user, is_system=False, **validated_data)
        try:
            movement.full_clean(exclude=["slug", "owner"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                getattr(exc, "message_dict", {"detail": exc.messages})
            )
        movement.save()
        if archived:
            UserMovementPreference.objects.update_or_create(
                user=request.user, movement=movement, defaults={"is_archived": True}
            )
        return movement

    def update(self, instance, validated_data):
        request = self.context["request"]
        archived = validated_data.pop("is_archived", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        try:
            instance.full_clean(exclude=["slug", "owner"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                getattr(exc, "message_dict", {"detail": exc.messages})
            )
        instance.save()
        if archived is not None:
            UserMovementPreference.objects.update_or_create(
                user=request.user,
                movement=instance,
                defaults={"is_archived": archived},
            )
            # La anotación is_archived del queryset puede estar desactualizada
            # tras el PATCH; el serializer debe reflejar el nuevo estado.
            instance.is_archived = bool(archived)
        return instance
