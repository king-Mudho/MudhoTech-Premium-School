from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import HomeworkEvaluationViewSet, HomeworkReportView, HomeworkViewSet
from .submission_views import HomeworkSubmitView, HomeworkSubmissionsView, HomeworkSubmissionFileView

app_name = "homework"

router = DefaultRouter()
router.register("homework", HomeworkViewSet, basename="homework")
router.register("evaluations", HomeworkEvaluationViewSet, basename="evaluation")

urlpatterns = [
    path("report/", HomeworkReportView.as_view(), name="report"),
    path("homework/<int:pk>/submit/", HomeworkSubmitView.as_view(), name="submit"),
    path("homework/<int:pk>/submissions/", HomeworkSubmissionsView.as_view(), name="submissions"),
    path("submission-files/<int:pk>/", HomeworkSubmissionFileView.as_view(), name="submission-file"),
    path("", include(router.urls)),
]
