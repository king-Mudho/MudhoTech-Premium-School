from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import HomeworkEvaluationViewSet, HomeworkReportView, HomeworkViewSet

app_name = "homework"

router = DefaultRouter()
router.register("homework", HomeworkViewSet, basename="homework")
router.register("evaluations", HomeworkEvaluationViewSet, basename="evaluation")

urlpatterns = [
    path("report/", HomeworkReportView.as_view(), name="report"),
    path("", include(router.urls)),
]
