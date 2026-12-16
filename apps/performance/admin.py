from django.contrib import admin

from .models import PerformanceEntry, PersonalRecord


@admin.register(PerformanceEntry)
class PerformanceEntryAdmin(admin.ModelAdmin):
    list_display = (
        "movement",
        "user",
        "result_value",
        "unit",
        "metric_label",
        "performed_at",
        "visibility",
    )
    list_filter = ("movement", "visibility", "performed_at")
    search_fields = ("movement__name", "user__email", "notes")
    autocomplete_fields = ("user", "movement", "session")
    date_hierarchy = "performed_at"
    readonly_fields = (
        "normalized_value",
        "duration_seconds",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        ("Resultado", {"fields": ("user", "movement", "session", "result_value", "unit")}),
        (
            "Modalidad",
            {"fields": ("repetitions", "is_unbroken", "duration_seconds", "normalized_value")},
        ),
        ("Contexto", {"fields": ("performed_at", "visibility", "notes")}),
        ("Auditoría", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="modalidad")
    def metric_label(self, obj):
        return obj.metric_label


@admin.register(PersonalRecord)
class PersonalRecordAdmin(admin.ModelAdmin):
    list_display = (
        "movement",
        "user",
        "metric_key",
        "performance_entry",
        "achieved_at",
        "updated_at",
    )
    list_filter = ("movement", "metric_key")
    search_fields = ("movement__name", "user__email")
    autocomplete_fields = ("user", "movement", "performance_entry")
    readonly_fields = ("created_at", "updated_at", "achieved_at")
