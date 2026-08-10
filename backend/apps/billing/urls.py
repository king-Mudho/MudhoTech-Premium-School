from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DiscountViewSet,
    FeeCategoryViewSet,
    FeeStructureLineViewSet,
    FeeStructureViewSet,
    FeeTypeViewSet,
    InvoiceViewSet,
    LearnerStatementView,
    OutstandingReportView,
    PaymentAllocationViewSet,
    PaymentViewSet,
)

app_name = "billing"

router = DefaultRouter()
router.register("fee-categories", FeeCategoryViewSet, basename="fee-category")
router.register("fee-types", FeeTypeViewSet, basename="fee-type")
router.register("fee-structures", FeeStructureViewSet, basename="fee-structure")
router.register("fee-structure-lines", FeeStructureLineViewSet, basename="fee-structure-line")
router.register("discounts", DiscountViewSet, basename="discount")
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("payments", PaymentViewSet, basename="payment")
router.register("allocations", PaymentAllocationViewSet, basename="allocation")

urlpatterns = [
    path("statement/", LearnerStatementView.as_view(), name="statement"),
    path("outstanding/", OutstandingReportView.as_view(), name="outstanding"),
    path("", include(router.urls)),
]
