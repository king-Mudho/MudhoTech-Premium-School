from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DepartmentViewSet,
    DesignationViewSet,
    StaffDocumentViewSet,
    StaffSummaryView,
    StaffViewSet,
)

app_name = "staff"

router = DefaultRouter()
router.register("staff", StaffViewSet, basename="staff")
router.register("departments", DepartmentViewSet, basename="department")
router.register("designations", DesignationViewSet, basename="designation")
router.register("documents", StaffDocumentViewSet, basename="document")

urlpatterns = [
    path("summary/", StaffSummaryView.as_view(), name="summary"),
    path("", include(router.urls)),
]
