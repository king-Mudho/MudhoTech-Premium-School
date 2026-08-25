from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    FollowUpsView,
    IncidentCategoryViewSet,
    IncidentLogView,
    IncidentTypeViewSet,
    IncidentViewSet,
    LearnerRecordView,
    TypeSummaryView,
)

app_name = "discipline"

router = DefaultRouter()
router.register("categories", IncidentCategoryViewSet, basename="category")
router.register("types", IncidentTypeViewSet, basename="type")
router.register("incidents", IncidentViewSet, basename="incident")

urlpatterns = [
    path("log/", IncidentLogView.as_view(), name="log"),
    path("follow-ups/", FollowUpsView.as_view(), name="follow-ups"),
    path("record/", LearnerRecordView.as_view(), name="record"),
    path("summary/", TypeSummaryView.as_view(), name="summary"),
    path("", include(router.urls)),
]
