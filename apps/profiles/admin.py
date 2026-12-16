from django.contrib import admin

from .models import UserProfile


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "username",
        "display_name",
        "user",
        "profile_visibility",
        "preferred_weight_unit",
        "timezone",
    )
    list_filter = ("profile_visibility", "preferred_weight_unit", "timezone")
    search_fields = ("username", "display_name", "user__email")
    readonly_fields = ("created_at", "updated_at")
