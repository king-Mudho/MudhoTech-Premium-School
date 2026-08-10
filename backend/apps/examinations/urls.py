from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ExamPaperViewSet, ExamResultViewSet, ExamViewSet, ReportCardView

app_name = "examinations"

router = DefaultRouter()
router.register("exams", ExamViewSet, basename="exam")
router.register("papers", ExamPaperViewSet, basename="paper")
router.register("results", ExamResultViewSet, basename="result")

urlpatterns = [
    path("report-card/", ReportCardView.as_view(), name="report-card"),
    path("", include(router.urls)),
]
