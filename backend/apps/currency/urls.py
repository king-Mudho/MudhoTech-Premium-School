from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ConvertView, ExchangeRateViewSet, RateIntegrityReportView

app_name = "currency"

router = DefaultRouter()
router.register("exchange-rates", ExchangeRateViewSet, basename="exchange-rate")

urlpatterns = [
    path("convert/", ConvertView.as_view(), name="convert"),
    path("rate-integrity/", RateIntegrityReportView.as_view(), name="rate-integrity"),
    path("", include(router.urls)),
]
