from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from apps.movements.models import Movement
from apps.training.models import TrainingSession

from .models import PerformanceEntry, PersonalRecord
from .services import (
    format_normalized,
    metric_key_label,
    normalize_entry_fields,
)


def _preferred_unit(serializer, obj=None) -> str:
    context_unit = serializer.context.get("preferred_unit")
    if context_unit:
        return context_unit
    request = serializer.context.get("request")
    if request is not None and request.user.is_authenticated:
        try:
            return request.user.profile.preferred_weight_unit
        except Exception:
            return "kg"
    return "kg"


class PerformanceEntrySerializer(serializers.ModelSerializer):
    movement = serializers.PrimaryKeyRelatedField(queryset=Movement.objects.none())
    session = serializers.PrimaryKeyRelatedField(
        queryset=TrainingSession.objects.none(), required=False, allow_null=True
    )
    result_value = serializers.DecimalField(
        max_digits=10, decimal_places=3, required=True
    )
    unit = serializers.CharField(required=False, allow_blank=True, max_length=8)
    repetitions = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=20
    )
    is_unbroken = serializers.BooleanField(required=False, default=False)
    performed_at = serializers.DateTimeField(required=False)
    visibility = serializers.ChoiceField(
        choices=PerformanceEntry.Visibility.choices,
        required=False,
        default=PerformanceEntry.Visibility.PRIVATE,
    )
    movement_name = serializers.CharField(source="movement.name", read_only=True)
    movement_type = serializers.CharField(
        source="movement.measurement_type", read_only=True
    )
    category = serializers.IntegerField(source="movement.category_id", read_only=True)
    category_name = serializers.CharField(
        source="movement.category.name", read_only=True
    )
    metric_key = serializers.CharField(read_only=True)
    metric_label = serializers.CharField(read_only=True)
    normalized_unit = serializers.CharField(read_only=True)
    display_value = serializers.SerializerMethodField()
    display_unit = serializers.SerializerMethodField()
    is_current_pr = serializers.SerializerMethodField()

    class Meta:
        model = PerformanceEntry
        fields = [
            "id",
            "movement",
            "movement_name",
            "movement_type",
            "category",
            "category_name",
            "session",
            "result_value",
            "unit",
            "normalized_value",
            "normalized_unit",
            "repetitions",
            "is_unbroken",
            "duration_seconds",
            "metric_key",
            "metric_label",
            "display_value",
            "display_unit",
            "is_current_pr",
            "notes",
            "performed_at",
            "visibility",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "normalized_value",
            "normalized_unit",
            "duration_seconds",
            "metric_key",
            "metric_label",
            "display_value",
            "display_unit",
            "is_current_pr",
            "movement_name",
            "movement_type",
            "category",
            "category_name",
            "created_at",
            "updated_at",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = request.user if request is not None else None
        if user is not None and user.is_authenticated:
            instance = self.instance
            if instance is not None and not isinstance(instance, list):
                current_id = instance.movement_id if instance.pk else None
            else:
                current_id = None
            archived_filter = Q(is_archived=False)
            if current_id:
                archived_filter |= Q(pk=current_id)
            movements = (
                Movement.objects.available_for(user)
                .with_archived(user)
                .filter(archived_filter)
                .order_by("name")
            )
            self.fields["movement"].queryset = movements
            self.fields["session"].queryset = TrainingSession.objects.filter(user=user)

    def validate(self, attrs):
        request = self.context["request"]
        session = attrs.get("session", getattr(self.instance, "session", None))
        if session is not None and session.user_id != request.user.id:
            raise serializers.ValidationError(
                {"session": "No puedes asociar una sesión de otro usuario."}
            )
        return attrs

    def _normalize_or_raise(self, entry):
        try:
            normalize_entry_fields(entry)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                getattr(exc, "message_dict", {"detail": exc.messages})
            )

    def create(self, validated_data):
        entry = PerformanceEntry(user=self.context["request"].user, **validated_data)
        if entry.performed_at is None:
            entry.performed_at = timezone.now()
        self._normalize_or_raise(entry)
        entry.save()
        return entry

    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        self._normalize_or_raise(instance)
        instance.save()
        return instance

    def get_display_value(self, obj) -> str:
        number, unit = format_normalized(
            obj.normalized_value,
            obj.movement.measurement_type,
            _preferred_unit(self, obj),
        )
        return f"{number} {unit}".strip()

    def get_display_unit(self, obj) -> str:
        _, unit = format_normalized(
            obj.normalized_value,
            obj.movement.measurement_type,
            _preferred_unit(self, obj),
        )
        return unit

    def get_is_current_pr(self, obj) -> bool:
        annotated = getattr(obj, "is_current_pr", None)
        if annotated is not None:
            return bool(annotated)
        return PersonalRecord.objects.filter(performance_entry=obj).exists()


class PersonalRecordSerializer(serializers.ModelSerializer):
    movement_name = serializers.CharField(source="movement.name", read_only=True)
    movement_type = serializers.CharField(
        source="movement.measurement_type", read_only=True
    )
    category = serializers.IntegerField(source="movement.category_id", read_only=True)
    category_name = serializers.CharField(
        source="movement.category.name", read_only=True
    )
    metric_label = serializers.CharField(read_only=True)
    result_value = serializers.DecimalField(
        source="performance_entry.result_value",
        max_digits=10,
        decimal_places=3,
        read_only=True,
    )
    unit = serializers.CharField(source="performance_entry.unit", read_only=True)
    normalized_value = serializers.DecimalField(
        source="performance_entry.normalized_value",
        max_digits=14,
        decimal_places=4,
        read_only=True,
    )
    normalized_unit = serializers.CharField(
        source="performance_entry.normalized_unit", read_only=True
    )
    repetitions = serializers.IntegerField(
        source="performance_entry.repetitions", read_only=True
    )
    is_unbroken = serializers.BooleanField(
        source="performance_entry.is_unbroken", read_only=True
    )
    performed_at = serializers.DateTimeField(
        source="performance_entry.performed_at", read_only=True
    )
    visibility = serializers.CharField(
        source="performance_entry.visibility", read_only=True
    )
    notes = serializers.CharField(source="performance_entry.notes", read_only=True)
    display_value = serializers.SerializerMethodField()
    display_unit = serializers.SerializerMethodField()

    class Meta:
        model = PersonalRecord
        fields = [
            "id",
            "movement",
            "movement_name",
            "movement_type",
            "category",
            "category_name",
            "metric_key",
            "metric_label",
            "performance_entry",
            "result_value",
            "unit",
            "normalized_value",
            "normalized_unit",
            "repetitions",
            "is_unbroken",
            "performed_at",
            "visibility",
            "notes",
            "display_value",
            "display_unit",
            "achieved_at",
            "updated_at",
        ]

    def get_display_value(self, obj) -> str:
        entry = obj.performance_entry
        number, unit = format_normalized(
            entry.normalized_value,
            entry.movement.measurement_type,
            _preferred_unit(self, obj),
        )
        return f"{number} {unit}".strip()

    def get_display_unit(self, obj) -> str:
        entry = obj.performance_entry
        _, unit = format_normalized(
            entry.normalized_value,
            entry.movement.measurement_type,
            _preferred_unit(self, obj),
        )
        return unit
