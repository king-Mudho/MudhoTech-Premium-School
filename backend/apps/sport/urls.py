from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    LearnerHistoryView,
    SportViewSet,
    TeamMembershipViewSet,
    TeamSheetView,
    TeamSummaryView,
    TeamViewSet,
    UnchargedPlayersView,
)

app_name = "sport"

router = DefaultRouter()
router.register("sports", SportViewSet, basename="sport")
router.register("teams", TeamViewSet, basename="team")
router.register("memberships", TeamMembershipViewSet, basename="membership")

urlpatterns = [
    path("team-sheet/", TeamSheetView.as_view(), name="team-sheet"),
    path("summary/", TeamSummaryView.as_view(), name="summary"),
    path("uncharged/", UnchargedPlayersView.as_view(), name="uncharged"),
    path("history/", LearnerHistoryView.as_view(), name="history"),
    path("", include(router.urls)),
]
