from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttendanceTypeViewSet,
    ClassAttendanceReportView,
    LearnerAttendanceSummaryView,
    LearnerAttendanceViewSet,
    LearnerRegisterView,
    MarkHolidayView,
    MarkRegisterView,
    MarkStaffRegisterView,
    StaffAttendanceViewSet,
)

app_name = "attendance"

router = DefaultRouter()
router.register("types", AttendanceTypeViewSet, basename="type")
router.register("learner-marks", LearnerAttendanceViewSet, basename="learner-mark")
router.register("staff-marks", StaffAttendanceViewSet, basename="staff-mark")

urlpatterns = [
    path("register/", LearnerRegisterView.as_view(), name="register"),
    path("register/mark/", MarkRegisterView.as_view(), name="mark-register"),
    path("register/holiday/", MarkHolidayView.as_view(), name="mark-holiday"),
    path("staff/mark/", MarkStaffRegisterView.as_view(), name="mark-staff-register"),
    path("summary/", LearnerAttendanceSummaryView.as_view(), name="summary"),
    path("report/", ClassAttendanceReportView.as_view(), name="report"),
    path("", include(router.urls)),
]
