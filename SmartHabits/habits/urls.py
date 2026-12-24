
from django.urls import path

from . import views

app_name = "habits"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("create/", views.create_habit, name="create_habit"),
    path("log/<int:habit_id>/", views.log_habit, name="log_habit"),

    path("analytics/", views.analytics, name="analytics"),

    path("import/", views.import_habit_logs, name="import_csv"),
    path("export/", views.export_habit_logs, name="export_csv"),
    path("export/sample/", views.download_sample_csv, name="sample_csv"),
    path(
        "analytics/export/",
        views.export_habit_analytics,
        name="export_analytics",
    ),
]
