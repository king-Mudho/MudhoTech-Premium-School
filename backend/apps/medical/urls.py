from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AccessLogView,
    AllergyTypeViewSet,
    FollowUpsView,
    LearnerHistoryView,
    MedicalAlertViewSet,
    MedicalPractitionerViewSet,
    MedicalRecordViewSet,
    StaffAlertsView,
)

app_name = "medical"

router = DefaultRouter()
router.register("practitioners", MedicalPractitionerViewSet, basename="practitioner")
router.register("allergies", AllergyTypeViewSet, basename="allergy")
router.register("alerts", MedicalAlertViewSet, basename="alert")
router.register("records", MedicalRecordViewSet, basename="record")

urlpatterns = [
    path("staff-alerts/", StaffAlertsView.as_view(), name="staff-alerts"),
    path("history/", LearnerHistoryView.as_view(), name="history"),
    path("follow-ups/", FollowUpsView.as_view(), name="follow-ups"),
    path("access-log/", AccessLogView.as_view(), name="access-log"),
    path("", include(router.urls)),
]
