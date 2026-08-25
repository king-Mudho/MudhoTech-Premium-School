from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DownloadCategoryViewSet,
    DownloadViewSet,
    NeverFetchedView,
    UsageReportView,
)

app_name = "downloads"

router = DefaultRouter()
router.register("categories", DownloadCategoryViewSet, basename="category")
router.register("files", DownloadViewSet, basename="file")

urlpatterns = [
    path("usage/", UsageReportView.as_view(), name="usage"),
    path("never-fetched/", NeverFetchedView.as_view(), name="never-fetched"),
    path("", include(router.urls)),
]
