from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ExamPaperViewSet, ExamResultViewSet, ExamViewSet, ReportCardView, ReportCardViewSet

app_name = "examinations"

router = DefaultRouter()
router.register("exams", ExamViewSet, basename="exam")
router.register("papers", ExamPaperViewSet, basename="paper")
router.register("results", ExamResultViewSet, basename="result")
router.register("report-cards", ReportCardViewSet, basename="report-card-doc")

urlpatterns = [
    path("report-card/", ReportCardView.as_view(), name="report-card"),
    path("", include(router.urls)),
]
