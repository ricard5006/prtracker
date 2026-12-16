from __future__ import annotations

from rest_framework import serializers

from .models import TrainingSession


class TrainingSessionSerializer(serializers.ModelSerializer):
    entries_count = serializers.SerializerMethodField()
    public_entries_count = serializers.SerializerMethodField()

    class Meta:
        model = TrainingSession
        fields = [
            "id",
            "title",
            "notes",
            "session_date",
            "entries_count",
            "public_entries_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "entries_count", "public_entries_count", "created_at", "updated_at"]

    def get_entries_count(self, obj) -> int:
        annotated = getattr(obj, "entries_count", None)
        return annotated if annotated is not None else obj.entries.count()

    def get_public_entries_count(self, obj) -> int:
        annotated = getattr(obj, "public_entries_count", None)
        if annotated is not None:
            return annotated
        return obj.entries.filter(visibility="PUBLIC").count()
