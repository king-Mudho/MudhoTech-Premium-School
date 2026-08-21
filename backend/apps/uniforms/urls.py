from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    UniformPaymentViewSet,
    UniformProductViewSet,
    UniformSaleLineListView,
    UniformSalesReportView,
    UniformSaleViewSet,
    UniformStatementView,
    UniformStockLevelView,
    UniformVariantViewSet,
)

app_name = "uniforms"

router = DefaultRouter()
router.register("products", UniformProductViewSet, basename="product")
router.register("variants", UniformVariantViewSet, basename="variant")
router.register("sales", UniformSaleViewSet, basename="sale")
router.register("payments", UniformPaymentViewSet, basename="payment")

urlpatterns = [
    path("stock/", UniformStockLevelView.as_view(), name="stock"),
    path("statement/", UniformStatementView.as_view(), name="statement"),
    path("sales-report/", UniformSalesReportView.as_view(), name="sales-report"),
    path(
        "sales/<int:pk>/line-list/",
        UniformSaleLineListView.as_view(),
        name="sale-lines",
    ),
    path("", include(router.urls)),
]
