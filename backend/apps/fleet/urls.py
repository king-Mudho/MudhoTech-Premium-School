from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CostCentreAnalysisView,
    CostCentreViewSet,
    OdometerReadingViewSet,
    VehicleExpenseView,
    VehicleViewSet,
)

app_name = "fleet"

router = DefaultRouter()
router.register("vehicles", VehicleViewSet, basename="vehicle")
router.register("readings", OdometerReadingViewSet, basename="reading")
router.register("cost-centres", CostCentreViewSet, basename="cost-centre")

urlpatterns = [
    path("expenses/", VehicleExpenseView.as_view(), name="expenses"),
    path("cost-centre-analysis/", CostCentreAnalysisView.as_view(), name="analysis"),
    path("", include(router.urls)),
]
