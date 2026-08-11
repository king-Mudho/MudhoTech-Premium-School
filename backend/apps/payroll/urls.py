from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    LeaveAllocationViewSet,
    LeaveRequestViewSet,
    LeaveTypeViewSet,
    PayrollRegisterView,
    PayrollRunViewSet,
    PayslipViewSet,
    SalaryComponentViewSet,
    SalaryStructureLineViewSet,
    SalaryStructureViewSet,
)

app_name = "payroll"

router = DefaultRouter()
router.register("components", SalaryComponentViewSet, basename="component")
router.register("structures", SalaryStructureViewSet, basename="structure")
router.register("structure-lines", SalaryStructureLineViewSet, basename="structure-line")
router.register("runs", PayrollRunViewSet, basename="run")
router.register("payslips", PayslipViewSet, basename="payslip")
router.register("leave-types", LeaveTypeViewSet, basename="leave-type")
router.register("leave-allocations", LeaveAllocationViewSet, basename="leave-allocation")
router.register("leave-requests", LeaveRequestViewSet, basename="leave-request")

urlpatterns = [
    path("register/", PayrollRegisterView.as_view(), name="register"),
    path("", include(router.urls)),
]
