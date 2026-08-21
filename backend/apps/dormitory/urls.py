from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BoarderRollView,
    HostelSummaryView,
    HostelViewSet,
    LearnerHistoryView,
    OccupancyView,
    RoomAllocationViewSet,
    RoomTypeViewSet,
    RoomViewSet,
)

app_name = "dormitory"

router = DefaultRouter()
router.register("hostels", HostelViewSet, basename="hostel")
router.register("room-types", RoomTypeViewSet, basename="room-type")
router.register("rooms", RoomViewSet, basename="room")
router.register("allocations", RoomAllocationViewSet, basename="allocation")

urlpatterns = [
    path("roll/", BoarderRollView.as_view(), name="roll"),
    path("occupancy/", OccupancyView.as_view(), name="occupancy"),
    path("summary/", HostelSummaryView.as_view(), name="summary"),
    path("history/", LearnerHistoryView.as_view(), name="history"),
    path("", include(router.urls)),
]
