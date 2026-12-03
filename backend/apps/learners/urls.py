from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .admission_applications import AdmissionApplicationViewSet
from .admission_documents import AdmissionDocumentViewSet

from .views import (
    ClassRegisterView,
    EnrolmentViewSet,
    GuardianViewSet,
    HouseViewSet,
    LearnerCategoryViewSet,
    LearnerDocumentViewSet,
    LearnerGuardianViewSet,
    LearnerSummaryView,
    LearnerViewSet,
    PromotionView,
)

app_name = "learners"

router = DefaultRouter()
router.register("learners", LearnerViewSet, basename="learner")
router.register("guardians", GuardianViewSet, basename="guardian")
router.register("learner-guardians", LearnerGuardianViewSet, basename="learner-guardian")
router.register("enrolments", EnrolmentViewSet, basename="enrolment")
router.register("applications", AdmissionApplicationViewSet, basename="application")
router.register("application-documents", AdmissionDocumentViewSet, basename="application-document")
router.register("categories", LearnerCategoryViewSet, basename="category")
router.register("houses", HouseViewSet, basename="house")
router.register("documents", LearnerDocumentViewSet, basename="document")

urlpatterns = [
    path("summary/", LearnerSummaryView.as_view(), name="summary"),
    path("class-register/", ClassRegisterView.as_view(), name="class-register"),
    path("promote/", PromotionView.as_view(), name="promote"),
    path("", include(router.urls)),
]
