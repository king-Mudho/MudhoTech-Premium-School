from django.urls import path

from .views import (
    AttendanceVsPerformanceView,
    DashboardView,
    SeriesListView,
    TrendView,
)

app_name = "analytics"

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("series/", SeriesListView.as_view(), name="series"),
    path("trend/", TrendView.as_view(), name="trend"),
    path(
        "attendance-vs-performance/",
        AttendanceVsPerformanceView.as_view(),
        name="attendance-vs-performance",
    ),
]
