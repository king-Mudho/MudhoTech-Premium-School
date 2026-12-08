import csv

from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.messaging.models import (
    Announcement,
    Campaign,
    CampaignRecipient,
    Channel,
    ChannelSettings,
    NotificationRule,
)
from apps.messaging.serializers import (
    AnnouncementSerializer,
    CampaignRecipientSerializer,
    CampaignSerializer,
    ChannelSettingsSerializer,
    ComposeCampaignSerializer,
    DeliveryReportSerializer,
    InboxItemSerializer,
    NotificationRuleSerializer,
    PostAnnouncementSerializer,
    PreviewSerializer,
    ReadershipSerializer,
    UnreadCountSerializer,
)
from apps.messaging.services import (
    announcement_service,
    campaign_service,
)
from apps.messaging.services.announcement_service import AnnouncementError
from apps.messaging.services.audience_service import AudienceError
from apps.messaging.services.campaign_service import CampaignError


def _error(exc, *, status_code=status.HTTP_409_CONFLICT):
    return build_error(exc.code, exc.message, status_code=status_code)


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def _resolve_segments(raw):
    """Turn `{kind, role, class_section}` ids into objects, once."""
    from apps.academics.models import ClassSection
    from apps.accounts.models import Role

    segments = []
    for item in raw:
        role = class_section = None
        if item.get("role"):
            role = Role.objects.filter(pk=item["role"]).first()
            if role is None:
                raise AudienceError("unknown_role", "That role does not exist.")
        if item.get("class_section"):
            class_section = ClassSection.objects.filter(
                pk=item["class_section"]
            ).first()
            if class_section is None:
                raise AudienceError(
                    "unknown_class_section", "That class-section does not exist."
                )
        segments.append(
            {"kind": item["kind"], "role": role, "class_section": class_section}
        )
    return segments


class AnnouncementViewSet(viewsets.ModelViewSet):
    """
    The notice board.

    ★ Who sees a notice is decided in SQL, in one place. Legacy's
    `Notification_model::get()` selected every row in the table and let the
    controller filter in PHP — and the line that set `createdby_name` sat
    *outside* the visibility branch, so a notice the reader could not see still
    produced its entry in the list.
    """

    #: For schema generation and basename inference only — every real read goes
    #: through `get_queryset()`, which narrows to the caller.
    queryset = Announcement.objects.none()
    serializer_class = AnnouncementSerializer
    permission_classes = [HasModulePermission]
    permission_module = "messaging.announcement"
    search_fields = ("title", "body")
    filterset_fields = ("is_active",)
    ordering_fields = ("publish_from", "notice_date", "created_at")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {
        "mark_read": "view",
        "readership": "change",
        "withdraw": "change",
    }

    def get_queryset(self):
        user = self.request.user
        if not getattr(user, "is_authenticated", False):
            return Announcement.objects.none()
        queryset = announcement_service.visible_to(
            user,
            include_unpublished=self.request.query_params.get("published") != "true",
        )
        return announcement_service.with_read_state(queryset, user)

    @extend_schema(
        parameters=[OpenApiParameter("published", str)],
        request=PostAnnouncementSerializer,
        responses=AnnouncementSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = PostAnnouncementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            announcement = announcement_service.post(
                title=data["title"],
                body=data["body"],
                segments=_resolve_segments(data["segments"]),
                notice_date=data.get("notice_date"),
                publish_from=data.get("publish_from"),
                publish_until=data.get("publish_until"),
                user=request.user,
            )
        except (AnnouncementError, AudienceError) as exc:
            return _error(exc)
        return Response(
            AnnouncementSerializer(announcement).data, status=status.HTTP_201_CREATED
        )

    def _not_yours(self, announcement):
        """BR-MSG-010. None when this user may manage the notice, else a 403."""
        if announcement_service.may_manage(self.request.user, announcement):
            return None
        return build_error(
            "not_your_notice",
            "Only the person who posted this notice, or whoever runs the board, "
            "can change it.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    def update(self, request, *args, **kwargs):
        announcement = self.get_object()
        denied = self._not_yours(announcement)
        if denied:
            return denied
        serializer = self.get_serializer(
            announcement, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        try:
            announcement_service.check_edit(
                announcement=announcement, changes=serializer.validated_data
            )
        except AnnouncementError as exc:
            return _error(exc)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)

    @extend_schema(request=None, responses=AnnouncementSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        announcement = self.get_object()
        denied = self._not_yours(announcement)
        if denied:
            return denied
        try:
            announcement = announcement_service.withdraw(
                announcement=announcement, user=request.user
            )
        except AnnouncementError as exc:
            return _error(exc)
        return Response(AnnouncementSerializer(announcement).data)

    @extend_schema(request=None, responses={200: None})
    @action(detail=True, methods=["post"], url_path="read")
    def mark_read(self, request, pk=None):
        """
        ★ BR-MSG-006. Reading twice is still read once.

        Legacy's `updateStatusforStaff()` checked for an existing read by
        `parent_id` and then inserted `staff_id`, so the check never matched and
        every click appended another row.
        """
        announcement = Announcement.objects.filter(pk=pk).first()
        if announcement is None:
            return build_error(
                "not_found", "That notice does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not announcement_service.may_read(request.user, announcement):
            return build_error(
                "not_for_you", "That notice was not posted to you.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        announcement_service.mark_read(announcement=announcement, user=request.user)
        return Response({"announcement": announcement.pk, "is_read": True})

    @extend_schema(responses=ReadershipSerializer)
    @action(detail=True, methods=["get"])
    def readership(self, request, pk=None):
        """How many of the people it was posted to have opened it."""
        announcement = self.get_object()
        denied = self._not_yours(announcement)
        if denied:
            return denied
        return Response(
            stringify_decimals(announcement_service.readership(announcement))
        )


class CampaignViewSet(viewsets.ModelViewSet):
    """
    Sending mail and SMS to the school.

    ★ BR-MSG-001. Every one of these endpoints is permissioned. Legacy's
    `admin/Mailsms.php` had one check across nine methods, on the method that
    renders the compose form, while `send_individual()`, `send_group()` and
    `send_class()` had none.
    """

    serializer_class = CampaignSerializer
    permission_classes = [HasModulePermission]
    permission_module = "messaging.campaign"
    search_fields = ("title", "body")
    filterset_fields = ("status", "source", "event")
    ordering_fields = ("created_at", "queued_at")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {
        "preview": "view",
        "report": "view",
        "recipients": "view",
        # ★ Sending is its own action, and it needs `approve` — a stronger
        # grant than composing a draft. A blast to the whole school costs money
        # and cannot be recalled.
        "send": "approve",
        "cancel": "change",
    }

    def get_queryset(self):
        queryset = Campaign.objects.prefetch_related("audience").all()
        if self.request.query_params.get("automatic") != "true":
            from apps.messaging.models import CampaignSource

            queryset = queryset.filter(source=CampaignSource.MANUAL)
        return queryset

    @extend_schema(
        parameters=[OpenApiParameter("automatic", str)],
        request=ComposeCampaignSerializer,
        responses=CampaignSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = ComposeCampaignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            campaign = campaign_service.compose(
                title=data["title"],
                body=data["body"],
                segments=_resolve_segments(data.get("segments", [])),
                send_email=data["send_email"],
                send_sms=data["send_sms"],
                send_in_app=data["send_in_app"],
                user=request.user,
            )
        except (CampaignError, AudienceError) as exc:
            return _error(exc)
        return Response(
            CampaignSerializer(campaign).data, status=status.HTTP_201_CREATED
        )

    def update(self, request, *args, **kwargs):
        campaign = self.get_object()
        if not campaign.is_editable:
            return build_error(
                "campaign_locked",
                f"{campaign.title} has been queued and cannot be changed.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(responses=PreviewSerializer)
    @action(detail=True, methods=["get"])
    def preview(self, request, pk=None):
        """
        ★ What this send would do, before it does it.

        Legacy resolved recipients only while sending, so how many messages a
        blast would cost was unknowable until it had been paid for.
        """
        return Response(
            stringify_decimals(campaign_service.preview(self.get_object()))
        )

    @extend_schema(request=None, responses=CampaignSerializer)
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        """★ The act, guarded. Needs `approve` on `messaging.campaign`."""
        try:
            campaign = campaign_service.queue(
                campaign=self.get_object(), user=request.user
            )
        except CampaignError as exc:
            return _error(exc)
        return Response(CampaignSerializer(campaign).data)

    @extend_schema(request=None, responses=CampaignSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            campaign = campaign_service.cancel(
                campaign=self.get_object(), user=request.user
            )
        except CampaignError as exc:
            return _error(exc)
        return Response(CampaignSerializer(campaign).data)

    @extend_schema(
        parameters=[OpenApiParameter("export", str)],
        responses=DeliveryReportSerializer,
    )
    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        """★ What actually happened — the question legacy could not answer."""
        campaign = self.get_object()
        result = campaign_service.delivery_report(campaign)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"campaign-{campaign.pk}-delivery.csv",
                ["Channel", "Kind", "Name", "Address", "Status", "Error", "Sent at"],
                [
                    [r.channel, r.kind, r.name, r.address, r.status, r.error,
                     r.sent_at.isoformat() if r.sent_at else ""]
                    for r in campaign.recipients.all()
                ],
            )
        return Response(stringify_decimals(result))

    @extend_schema(
        parameters=[OpenApiParameter("failed", str)],
        responses=CampaignRecipientSerializer(many=True),
    )
    @action(detail=True, methods=["get"])
    def recipients(self, request, pk=None):
        campaign = self.get_object()
        rows = (
            campaign_service.failures(campaign)
            if request.query_params.get("failed") == "true"
            else campaign.recipients.all()
        )
        page = self.paginate_queryset(rows)
        serializer = CampaignRecipientSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class InboxView(APIView):
    """
    In-app messages addressed to the person asking.

    Not permissioned by module: your own messages are yours. Everything here is
    filtered to `request.user` in the service.
    """

    @extend_schema(
        parameters=[OpenApiParameter("unread", str)],
        responses=InboxItemSerializer(many=True),
    )
    def get(self, request):
        rows = campaign_service.inbox(
            request.user, unread_only=request.query_params.get("unread") == "true"
        )
        return Response(InboxItemSerializer(rows, many=True).data)


class InboxReadView(APIView):
    """Marking one of your own messages read."""

    @extend_schema(request=None, responses={200: None})
    def post(self, request, pk):
        recipient = CampaignRecipient.objects.filter(
            pk=pk, channel=Channel.IN_APP
        ).first()
        if recipient is None:
            return build_error(
                "not_found", "That message does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        try:
            campaign_service.mark_read(recipient=recipient, user=request.user)
        except CampaignError as exc:
            return _error(exc, status_code=status.HTTP_403_FORBIDDEN)
        return Response({"id": recipient.pk, "is_read": True})


class UnreadCountView(APIView):
    """The badge. Own data only."""

    @extend_schema(responses=UnreadCountSerializer)
    def get(self, request):
        announcements = announcement_service.unread_count(request.user)
        messages = campaign_service.inbox(request.user, unread_only=True).count()
        return Response(
            {
                "announcements": announcements,
                "messages": messages,
                "total": announcements + messages,
            }
        )


class ChannelSettingsView(APIView):
    """
    ★ BR-MSG-008. Operating choices only — there is no credential here to leak.

    Legacy's `Smsconfig.php` carried one permission check across eight methods,
    on `index()`, while the six that *wrote* the gateway credentials had none.
    """

    permission_classes = [HasModulePermission]
    permission_module = "messaging.settings"
    permission_action_map = {"get": "view", "patch": "change"}

    @extend_schema(responses=ChannelSettingsSerializer)
    def get(self, request):
        return Response(
            ChannelSettingsSerializer(campaign_service.channel_settings()).data
        )

    @extend_schema(
        request=ChannelSettingsSerializer, responses=ChannelSettingsSerializer
    )
    def patch(self, request):
        row = campaign_service.channel_settings()
        serializer = ChannelSettingsSerializer(row, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)


class NotificationRuleViewSet(viewsets.ModelViewSet):
    """
    Which channels an event uses.

    Only events with a real trigger exist. Legacy seeded five types and wired
    the gateways behind four of them to code paths that silently did nothing
    when unconfigured, so "off" and "never built" looked identical.
    """

    queryset = NotificationRule.objects.all()
    serializer_class = NotificationRuleSerializer
    permission_classes = [HasModulePermission]
    permission_module = "messaging.settings"
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)
