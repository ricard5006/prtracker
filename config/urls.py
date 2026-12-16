from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("api/v1/", include("config.api_urls")),
    path("u/", include("apps.profiles.public_urls")),
    path("app/", include("apps.profiles.urls")),
    path("app/", include("apps.movements.urls")),
    path("app/", include("apps.training.urls")),
    path("app/", include("apps.performance.urls")),
    path("", include("apps.accounts.urls")),
]
