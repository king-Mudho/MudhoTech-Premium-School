from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    LearnerHistoryView,
    RouteSummaryView,
    RouteViewSet,
    TransportAllocationViewSet,
    TransportRollView,
    UnchargedRidersView,
    VehicleAssignmentViewSet,
)

app_name = "transport"

router = DefaultRouter()
router.register("routes", RouteViewSet, basename="route")
router.register("assignments", VehicleAssignmentViewSet, basename="assignment")
router.register("allocations", TransportAllocationViewSet, basename="allocation")

urlpatterns = [
    path("roll/", TransportRollView.as_view(), name="roll"),
    path("summary/", RouteSummaryView.as_view(), name="summary"),
    path("uncharged/", UnchargedRidersView.as_view(), name="uncharged"),
    path("history/", LearnerHistoryView.as_view(), name="history"),
    path("", include(router.urls)),
]
