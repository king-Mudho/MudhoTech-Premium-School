from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcademicSummaryView,
    ClassLevelViewSet,
    ClassSectionViewSet,
    ClassTeacherViewSet,
    DayChoicesView,
    SectionViewSet,
    SubjectAllocationViewSet,
    SubjectViewSet,
    TimetableSlotViewSet,
)

app_name = "academics"

router = DefaultRouter()
router.register("class-levels", ClassLevelViewSet, basename="class-level")
router.register("sections", SectionViewSet, basename="section")
router.register("class-sections", ClassSectionViewSet, basename="class-section")
router.register("subjects", SubjectViewSet, basename="subject")
router.register("subject-allocations", SubjectAllocationViewSet, basename="subject-allocation")
router.register("class-teachers", ClassTeacherViewSet, basename="class-teacher")
router.register("timetable-slots", TimetableSlotViewSet, basename="timetable-slot")

urlpatterns = [
    path("summary/", AcademicSummaryView.as_view(), name="summary"),
    path("days/", DayChoicesView.as_view(), name="days"),
    path("", include(router.urls)),
]
