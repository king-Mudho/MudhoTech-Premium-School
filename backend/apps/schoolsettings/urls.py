from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcademicTermViewSet,
    AcademicYearViewSet,
    CurrencyViewSet,
    CurrentContextView,
    GradeBandViewSet,
    GradeScaleViewSet,
    NumberSequenceViewSet,
    SchoolLogoView,
    SchoolView,
)

app_name = "schoolsettings"

router = DefaultRouter()
router.register("currencies", CurrencyViewSet, basename="currency")
router.register("academic-years", AcademicYearViewSet, basename="academic-year")
router.register("academic-terms", AcademicTermViewSet, basename="academic-term")
router.register("grade-scales", GradeScaleViewSet, basename="grade-scale")
router.register("grade-bands", GradeBandViewSet, basename="grade-band")
router.register("number-sequences", NumberSequenceViewSet, basename="number-sequence")

urlpatterns = [
    path("school/", SchoolView.as_view(), name="school"),
    path("school/logo/", SchoolLogoView.as_view(), name="school-logo"),
    path("current-context/", CurrentContextView.as_view(), name="current-context"),
    path("", include(router.urls)),
]
