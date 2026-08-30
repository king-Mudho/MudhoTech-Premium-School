from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AnnouncementViewSet,
    CampaignViewSet,
    ChannelSettingsView,
    InboxReadView,
    InboxView,
    NotificationRuleViewSet,
    UnreadCountView,
)

app_name = "messaging"

router = DefaultRouter()
router.register("announcements", AnnouncementViewSet, basename="announcement")
router.register("campaigns", CampaignViewSet, basename="campaign")
router.register("rules", NotificationRuleViewSet, basename="rule")

urlpatterns = [
    path("inbox/", InboxView.as_view(), name="inbox"),
    path("inbox/<int:pk>/read/", InboxReadView.as_view(), name="inbox-read"),
    path("unread/", UnreadCountView.as_view(), name="unread"),
    path("channels/", ChannelSettingsView.as_view(), name="channels"),
    path("", include(router.urls)),
]
