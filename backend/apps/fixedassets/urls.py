from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AssetCategoryViewSet,
    AssetDisposalViewSet,
    AssetRegisterView,
    AssetViewSet,
    DepreciationMethodViewSet,
    DepreciationRunViewSet,
    DepreciationScheduleView,
)

app_name = "fixedassets"

router = DefaultRouter()
router.register("methods", DepreciationMethodViewSet, basename="method")
router.register("categories", AssetCategoryViewSet, basename="category")
router.register("assets", AssetViewSet, basename="asset")
router.register("disposals", AssetDisposalViewSet, basename="disposal")
router.register("runs", DepreciationRunViewSet, basename="run")

urlpatterns = [
    path("register/", AssetRegisterView.as_view(), name="register"),
    path("schedule/", DepreciationScheduleView.as_view(), name="schedule"),
    path("", include(router.urls)),
]
