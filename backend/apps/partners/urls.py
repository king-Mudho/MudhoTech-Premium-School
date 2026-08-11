from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    LinePreviewView,
    OutstandingView,
    PartnerInvoiceViewSet,
    PartnerSettlementViewSet,
    PartnerViewSet,
)

app_name = "partners"

router = DefaultRouter()
router.register("partners", PartnerViewSet, basename="partner")
router.register("invoices", PartnerInvoiceViewSet, basename="invoice")
router.register("settlements", PartnerSettlementViewSet, basename="settlement")

urlpatterns = [
    path("line-preview/", LinePreviewView.as_view(), name="line-preview"),
    path("outstanding/", OutstandingView.as_view(), name="outstanding"),
    path("", include(router.urls)),
]
