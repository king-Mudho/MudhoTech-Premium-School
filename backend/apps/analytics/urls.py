from django.urls import path

from .views import (
    AttendanceVsPerformanceView,
    BreakdownMeasuresView,
    BreakdownView,
    DashboardView,
    SeriesListView,
    TrendView,
)

app_name = "analytics"

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("series/", SeriesListView.as_view(), name="series"),
    path("trend/", TrendView.as_view(), name="trend"),
    path("breakdown/", BreakdownView.as_view(), name="breakdown"),
    path("breakdown/measures/", BreakdownMeasuresView.as_view(), name="breakdown-measures"),
    path(
        "attendance-vs-performance/",
        AttendanceVsPerformanceView.as_view(),
        name="attendance-vs-performance",
    ),
]
