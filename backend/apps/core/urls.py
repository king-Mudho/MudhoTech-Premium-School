from django.urls import path

from .views import (HealthView, KnowledgeAssistantView, PersonalHomeworkAttachmentView, PersonalPortalView,
                    PersonalHistoryView, PersonalLearnerDetailsView, PersonalReportCardView, PersonalStatementView)

app_name = "core"

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("knowledge/", KnowledgeAssistantView.as_view(), name="knowledge"),
    path("personal-portal/", PersonalPortalView.as_view(), name="personal-portal"),
    path("personal-portal/homework/<int:pk>/attachment/", PersonalHomeworkAttachmentView.as_view(), name="personal-homework-attachment"),
    path("personal-portal/learners/<int:pk>/", PersonalLearnerDetailsView.as_view(), name="personal-learner"),
    path("personal-portal/learners/<int:pk>/history/", PersonalHistoryView.as_view(), name="personal-history"),
    path("personal-portal/learners/<int:pk>/statement/", PersonalStatementView.as_view(), name="personal-statement"),
    path("personal-portal/learners/<int:pk>/report-cards/<int:exam_id>/", PersonalReportCardView.as_view(), name="personal-report-card"),
]
