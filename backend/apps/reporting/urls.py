from django.urls import path

from .views import (
    AssetImpairmentView,
    AssetListingView,
    CashFlowView,
    ReportCatalogueView,
    StatementPackView,
)

app_name = "reporting"

urlpatterns = [
    path("", ReportCatalogueView.as_view(), name="catalogue"),
    path("cash-flow/", CashFlowView.as_view(), name="cash-flow"),
    path("statements/", StatementPackView.as_view(), name="statements"),
    path("asset-listings/", AssetListingView.as_view(), name="asset-listings"),
    path(
        "asset-impairments/",
        AssetImpairmentView.as_view(),
        name="asset-impairments",
    ),
]
