from django.urls import path

from . import views

urlpatterns = [
    path("log/", views.LogEntryView.as_view(), name="log_entry"),
    path("log/<int:pk>/edit/", views.EntryUpdateView.as_view(), name="entry_edit"),
    path("log/<int:pk>/delete/", views.delete_entry, name="entry_delete"),
    path("history/", views.HistoryView.as_view(), name="history"),
    path("stats/", views.StatsView.as_view(), name="stats"),
]
