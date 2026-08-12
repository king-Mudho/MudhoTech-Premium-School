from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BookViewSet,
    CatalogueView,
    LibraryMemberViewSet,
    LibrarySettingsView,
    LoanViewSet,
    OverdueView,
)

app_name = "library"

router = DefaultRouter()
router.register("books", BookViewSet, basename="book")
router.register("members", LibraryMemberViewSet, basename="member")
router.register("loans", LoanViewSet, basename="loan")

urlpatterns = [
    path("overdue/", OverdueView.as_view(), name="overdue"),
    path("catalogue/", CatalogueView.as_view(), name="catalogue"),
    path("settings/", LibrarySettingsView.as_view(), name="settings"),
    path("", include(router.urls)),
]
