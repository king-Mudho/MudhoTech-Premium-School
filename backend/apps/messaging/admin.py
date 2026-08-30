from django.contrib import admin

from apps.messaging.models import (
    Announcement,
    AnnouncementAudience,
    AnnouncementRead,
    Campaign,
    CampaignAudience,
    CampaignRecipient,
    ChannelSettings,
    NotificationRule,
)


class AnnouncementAudienceInline(admin.TabularInline):
    model = AnnouncementAudience
    extra = 0


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "notice_date", "publish_from", "publish_until", "is_active")
    list_filter = ("is_active",)
    search_fields = ("title", "body")
    inlines = [AnnouncementAudienceInline]


@admin.register(AnnouncementRead)
class AnnouncementReadAdmin(admin.ModelAdmin):
    list_display = ("announcement", "user", "read_at")
    search_fields = ("announcement__title", "user__username")

    def has_add_permission(self, request):
        return False


class CampaignAudienceInline(admin.TabularInline):
    model = CampaignAudience
    extra = 0


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "source", "queued_at", "completed_at")
    list_filter = ("status", "source", "send_email", "send_sms", "send_in_app")
    search_fields = ("title", "body")
    readonly_fields = ("status", "queued_at", "started_at", "completed_at", "error")
    inlines = [CampaignAudienceInline]


@admin.register(CampaignRecipient)
class CampaignRecipientAdmin(admin.ModelAdmin):
    """The delivery record. Readable here, never editable."""

    list_display = ("campaign", "channel", "name", "address", "status", "sent_at")
    list_filter = ("channel", "status", "kind")
    search_fields = ("name", "address", "campaign__title")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ChannelSettings)
class ChannelSettingsAdmin(admin.ModelAdmin):
    """Operating choices only. Credentials come from the environment."""

    list_display = ("__str__", "email_enabled", "sms_enabled", "sms_provider")

    def has_add_permission(self, request):
        return not ChannelSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(NotificationRule)
class NotificationRuleAdmin(admin.ModelAdmin):
    list_display = ("event", "send_email", "send_sms", "send_in_app", "is_active")

    def has_add_permission(self, request):
        return False
