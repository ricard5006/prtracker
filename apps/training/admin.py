from django.contrib import admin

from .models import TrainingSession


@admin.register(TrainingSession)
class TrainingSessionAdmin(admin.ModelAdmin):
    list_display = ("display_title", "user", "session_date", "created_at")
    list_filter = ("session_date",)
    search_fields = ("title", "notes", "user__email")
    autocomplete_fields = ("user",)
    date_hierarchy = "session_date"
    readonly_fields = ("created_at", "updated_at")
