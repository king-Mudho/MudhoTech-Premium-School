from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CertificateLayoutViewSet,
    SignatoryViewSet,
    CertificateTemplateViewSet,
    DesignCatalogueView,
    ExpiringCardsView,
    IdCardTemplateViewSet,
    IssueRegisterView,
    IssuedDocumentViewSet,
    LearnerDocumentsView,
    VerifyDocumentView,
)

app_name = "certificates"

router = DefaultRouter()
router.register("designs", CertificateTemplateViewSet, basename="design")
router.register("id-card-designs", IdCardTemplateViewSet, basename="id-card-design")
router.register("issued", IssuedDocumentViewSet, basename="issued")
router.register("layouts", CertificateLayoutViewSet, basename="layout")
router.register("signatories", SignatoryViewSet, basename="signatory")

urlpatterns = [
    path("register/", IssueRegisterView.as_view(), name="register"),
    path("expiring/", ExpiringCardsView.as_view(), name="expiring"),
    path("learner/", LearnerDocumentsView.as_view(), name="learner"),
    path("catalogue/", DesignCatalogueView.as_view(), name="catalogue"),
    path("verify/<str:token>/", VerifyDocumentView.as_view(), name="verify"),
    path("", include(router.urls)),
]
