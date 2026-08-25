from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CallSummaryView,
    ComplaintTypeViewSet,
    ComplaintViewSet,
    EnquirySummaryView,
    EnquiryViewSet,
    OnSiteView,
    OpenTicketsView,
    PhoneCallViewSet,
    PostalItemViewSet,
    PostalRegisterView,
    ReferenceSourceViewSet,
    VisitPurposeViewSet,
    VisitorLogViewSet,
)

app_name = "helpdesk"

router = DefaultRouter()
router.register("references", ReferenceSourceViewSet, basename="reference")
router.register("visit-purposes", VisitPurposeViewSet, basename="visit-purpose")
router.register("complaint-types", ComplaintTypeViewSet, basename="complaint-type")
router.register("enquiries", EnquiryViewSet, basename="enquiry")
router.register("complaints", ComplaintViewSet, basename="complaint")
router.register("visitors", VisitorLogViewSet, basename="visitor")
router.register("calls", PhoneCallViewSet, basename="call")
router.register("postal", PostalItemViewSet, basename="postal")

urlpatterns = [
    path("on-site/", OnSiteView.as_view(), name="on-site"),
    path("open-tickets/", OpenTicketsView.as_view(), name="open-tickets"),
    path("enquiry-summary/", EnquirySummaryView.as_view(), name="enquiry-summary"),
    path("call-summary/", CallSummaryView.as_view(), name="call-summary"),
    path("postal-register/", PostalRegisterView.as_view(), name="postal-register"),
    path("", include(router.urls)),
]
