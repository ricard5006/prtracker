from django.contrib import admin

from .models import Movement, MovementCategory, UserMovementPreference


@admin.register(MovementCategory)
class MovementCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sort_order")
    list_editable = ("sort_order",)
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Movement)
class MovementAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "measurement_type",
        "is_system",
        "is_shared",
        "is_active",
        "owner",
    )
    list_filter = ("is_system", "is_active", "is_shared", "measurement_type", "category")
    search_fields = ("name", "owner__email")
    readonly_fields = ("slug", "created_at", "updated_at")
    autocomplete_fields = ("owner",)


@admin.register(UserMovementPreference)
class UserMovementPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "movement", "is_archived", "updated_at")
    list_filter = ("is_archived",)
    search_fields = ("user__email", "movement__name")
    autocomplete_fields = ("user", "movement")
