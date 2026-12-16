from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.api import MeView
from apps.movements.api import MovementViewSet
from apps.performance.api import PerformanceEntryViewSet, PersonalRecordViewSet
from apps.profiles.api import PublicProfileView, PublicRecordListView
from apps.training.api import TrainingSessionViewSet

router = DefaultRouter()
router.register("movements", MovementViewSet, basename="movement")
router.register("sessions", TrainingSessionViewSet, basename="session")
router.register("performance", PerformanceEntryViewSet, basename="performance")
router.register("personal-records", PersonalRecordViewSet, basename="personal-record")

urlpatterns = [
    path("me/", MeView.as_view(), name="api-me"),
    path(
        "profiles/<str:username>/records/",
        PublicRecordListView.as_view(),
        name="api-public-records",
    ),
    path(
        "profiles/<str:username>/",
        PublicProfileView.as_view(),
        name="api-public-profile",
    ),
    path("", include(router.urls)),
]
