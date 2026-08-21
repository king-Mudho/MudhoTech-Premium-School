from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ItemCategoryViewSet,
    ItemIssueViewSet,
    ItemViewSet,
    MovementLedgerView,
    OutstandingIssuesView,
    StockMovementViewSet,
    StockReportView,
    StoreViewSet,
)

app_name = "inventory"

router = DefaultRouter()
router.register("categories", ItemCategoryViewSet, basename="category")
router.register("stores", StoreViewSet, basename="store")
router.register("items", ItemViewSet, basename="item")
router.register("movements", StockMovementViewSet, basename="movement")
router.register("issues", ItemIssueViewSet, basename="issue")

urlpatterns = [
    path("stock/", StockReportView.as_view(), name="stock"),
    path("ledger/", MovementLedgerView.as_view(), name="ledger"),
    path("outstanding/", OutstandingIssuesView.as_view(), name="outstanding"),
    path("", include(router.urls)),
]
