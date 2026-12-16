from django.urls import path

from .views import PublicProfileView

urlpatterns = [
    path("<str:username>/", PublicProfileView.as_view(), name="public_profile"),
]
