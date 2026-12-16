from django.urls import path

from . import views

urlpatterns = [
    path("movements/", views.MovementListView.as_view(), name="movement_list"),
    path(
        "movements/<int:pk>/edit/",
        views.MovementUpdateView.as_view(),
        name="movement_edit",
    ),
    path(
        "movements/<int:pk>/archive/",
        views.toggle_archive,
        name="movement_toggle_archive",
    ),
]
