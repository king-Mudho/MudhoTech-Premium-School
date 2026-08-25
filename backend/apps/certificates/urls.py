from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CertificateTemplateViewSet,
    ExpiringCardsView,
    IdCardTemplateViewSet,
    IssueRegisterView,
    IssuedDocumentViewSet,
    LearnerDocumentsView,
)

app_name = "certificates"

router = DefaultRouter()
router.register("designs", CertificateTemplateViewSet, basename="design")
router.register("id-card-designs", IdCardTemplateViewSet, basename="id-card-design")
router.register("issued", IssuedDocumentViewSet, basename="issued")

urlpatterns = [
    path("register/", IssueRegisterView.as_view(), name="register"),
    path("expiring/", ExpiringCardsView.as_view(), name="expiring"),
    path("learner/", LearnerDocumentsView.as_view(), name="learner"),
    path("", include(router.urls)),
]
