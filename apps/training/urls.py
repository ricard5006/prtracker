from django.urls import path

from . import views

urlpatterns = [
    path("sessions/", views.SessionListView.as_view(), name="session_list"),
    path(
        "sessions/<int:pk>/",
        views.SessionDetailView.as_view(),
        name="session_detail",
    ),
    path(
        "sessions/<int:pk>/edit/",
        views.SessionUpdateView.as_view(),
        name="session_edit",
    ),
    path(
        "sessions/<int:pk>/delete/",
        views.delete_session,
        name="session_delete",
    ),
]
