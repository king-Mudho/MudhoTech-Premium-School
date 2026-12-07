from rest_framework import serializers

from apps.messaging.models import (
    Announcement,
    AnnouncementAudience,
    AudienceKind,
    Campaign,
    CampaignAudience,
    CampaignRecipient,
    ChannelSettings,
    NotificationEvent,
    NotificationRule,
)


class AudienceSegmentSerializer(serializers.Serializer):
    """
    One clause of an audience.

    ★ A typed segment, not three `varchar(10)` flags holding `'Yes'`/`'No'`.
    """

    kind = serializers.ChoiceField(choices=AudienceKind.choices)
    role = serializers.IntegerField(required=False, allow_null=True)
    class_section = serializers.IntegerField(required=False, allow_null=True)


class AnnouncementAudienceSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True, default=None)
    class_section_name = serializers.CharField(
        source="class_section.label", read_only=True, default=None
    )

    class Meta:
        model = AnnouncementAudience
        fields = (
            "id", "kind", "kind_display", "role", "role_name",
            "class_section", "class_section_name",
        )
        read_only_fields = fields


class AnnouncementSerializer(serializers.ModelSerializer):
    audience = AnnouncementAudienceSerializer(many=True, read_only=True)
    posted_by_name = serializers.CharField(
        source="created_by.username", read_only=True, default=None
    )
    #: Derived from the publish window — legacy stored a publish date and never
    #: read it.
    is_published = serializers.BooleanField(read_only=True)
    #: Present only on the reader's list, where it is annotated.
    is_read = serializers.BooleanField(read_only=True, required=False)
    #: BR-MSG-010. Whether the person asking may edit, take down or see the
    #: readership of this notice: its poster, or whoever runs the board.
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = (
            "id", "title", "body", "notice_date", "publish_from", "publish_until",
            "is_active", "is_published", "is_read", "audience", "posted_by_name",
            "created_at", "can_manage",
        )
        read_only_fields = ("is_active", "created_at")

    def get_can_manage(self, obj) -> bool:
        from apps.messaging.services import announcement_service

        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        return announcement_service.may_manage(user, obj)


class PostAnnouncementSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()
    segments = AudienceSegmentSerializer(many=True)
    notice_date = serializers.DateField(required=False, allow_null=True)
    publish_from = serializers.DateField(required=False, allow_null=True)
    publish_until = serializers.DateField(required=False, allow_null=True)


class CampaignAudienceSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True, default=None)
    class_section_name = serializers.CharField(
        source="class_section.label", read_only=True, default=None
    )

    class Meta:
        model = CampaignAudience
        fields = (
            "id", "kind", "kind_display", "role", "role_name",
            "class_section", "class_section_name",
        )
        read_only_fields = fields


class CampaignSerializer(serializers.ModelSerializer):
    audience = CampaignAudienceSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.username", read_only=True, default=None
    )
    channels = serializers.ListField(read_only=True)
    is_editable = serializers.BooleanField(read_only=True)

    class Meta:
        model = Campaign
        fields = (
            "id", "title", "body", "send_email", "send_sms", "send_in_app",
            "channels", "status", "status_display", "source", "event",
            "queued_at", "started_at", "completed_at", "error",
            "audience", "created_by_name", "created_at", "is_editable",
        )
        # ★ Status moves through the service, never by a PATCH. Legacy had no
        # status at all — a `messages` row recorded that something was composed
        # and nothing about what happened to it.
        read_only_fields = (
            "status", "source", "event", "queued_at", "started_at",
            "completed_at", "error", "created_at",
        )


class ComposeCampaignSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    body = serializers.CharField()
    segments = AudienceSegmentSerializer(many=True, required=False, default=list)
    send_email = serializers.BooleanField(required=False, default=False)
    send_sms = serializers.BooleanField(required=False, default=False)
    send_in_app = serializers.BooleanField(required=False, default=True)


class CampaignRecipientSerializer(serializers.ModelSerializer):
    channel_display = serializers.CharField(
        source="get_channel_display", read_only=True
    )
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = CampaignRecipient
        fields = (
            "id", "campaign", "channel", "channel_display", "kind", "kind_display",
            "name", "address", "status", "status_display", "error", "sent_at",
            "read_at",
        )
        read_only_fields = fields


class InboxItemSerializer(serializers.ModelSerializer):
    """One in-app message as its recipient sees it."""

    title = serializers.CharField(source="campaign.title", read_only=True)
    body = serializers.CharField(source="campaign.body", read_only=True)
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = CampaignRecipient
        fields = ("id", "campaign", "title", "body", "sent_at", "read_at", "is_read")
        read_only_fields = fields

    def get_is_read(self, obj) -> bool:
        return obj.read_at is not None


class ChannelSettingsSerializer(serializers.ModelSerializer):
    """
    ★ BR-MSG-008. There is no credential field here to leak.

    Legacy stored the SMTP password and every gateway API token in the database
    and rendered the password back into the settings form. Credentials here come
    from the environment and are never serialised.
    """

    email_configured = serializers.SerializerMethodField()
    sms_provider_display = serializers.CharField(
        source="get_sms_provider_display", read_only=True
    )

    class Meta:
        model = ChannelSettings
        fields = (
            "id", "email_enabled", "email_from_name", "email_configured",
            "sms_enabled", "sms_provider", "sms_provider_display",
            "sms_sender_id", "daily_sms_cap",
        )
        read_only_fields = ("id",)

    def get_email_configured(self, obj) -> bool:
        from apps.messaging.services import gateways

        return gateways.email_is_configured()


class NotificationRuleSerializer(serializers.ModelSerializer):
    event_display = serializers.CharField(source="get_event_display", read_only=True)
    channels = serializers.ListField(read_only=True)

    class Meta:
        model = NotificationRule
        fields = (
            "id", "event", "event_display", "send_email", "send_sms",
            "send_in_app", "is_active", "channels",
        )
        read_only_fields = ("event",)


# ------------------------------------------------------- report response shapes


class ChannelCountSerializer(serializers.Serializer):
    reachable = serializers.IntegerField()
    no_address = serializers.IntegerField()


class PreviewSerializer(serializers.Serializer):
    campaign = serializers.IntegerField()
    people = serializers.IntegerField()
    by_kind = serializers.DictField(child=serializers.IntegerField())
    by_channel = serializers.DictField(child=ChannelCountSerializer())


class DeliveryReportSerializer(serializers.Serializer):
    campaign = serializers.IntegerField()
    title = serializers.CharField()
    status = serializers.CharField()
    queued_at = serializers.DateTimeField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)
    total = serializers.IntegerField()
    sent = serializers.IntegerField()
    failed = serializers.IntegerField()
    skipped = serializers.IntegerField()
    by_channel = serializers.DictField()


class ReadershipSerializer(serializers.Serializer):
    announcement = serializers.IntegerField()
    title = serializers.CharField()
    audience = serializers.IntegerField()
    with_logins = serializers.IntegerField()
    read = serializers.IntegerField()
    unread = serializers.IntegerField()
    read_pct = serializers.FloatField()


class UnreadCountSerializer(serializers.Serializer):
    announcements = serializers.IntegerField()
    messages = serializers.IntegerField()
    total = serializers.IntegerField()
