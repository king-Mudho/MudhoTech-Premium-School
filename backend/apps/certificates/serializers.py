from rest_framework import serializers

from apps.certificates.models import (
    Signatory,
    CertificateLayout,
    CertificateLayoutVersion,
    CertificateTemplate,
    IdCardTemplate,
    IssuedDocument,
    TemplateEvent,
)


class TemplateEventSerializer(serializers.ModelSerializer):
    action_display = serializers.CharField(source="get_action_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = TemplateEvent
        fields = ("id", "action", "action_display", "status", "status_display", "note", "fields",
                  "actor", "actor_name", "created_at")
        read_only_fields = fields

    def get_actor_name(self, obj) -> str:
        if obj.actor is None:
            return "System" if obj.action == TemplateEvent.Action.UPGRADED else ""
        return obj.actor.full_name or obj.actor.get_username()


class ReviewFieldsMixin(serializers.Serializer):
    """Status, and the last review step, for the design lists."""

    status_display = serializers.CharField(source="get_status_display", read_only=True)
    last_event = serializers.SerializerMethodField()

    def get_last_event(self, obj) -> dict | None:
        event = obj.events.select_related("actor").order_by("-created_at", "-id").first()
        return TemplateEventSerializer(event).data if event else None


class CertificateTemplateSerializer(ReviewFieldsMixin, serializers.ModelSerializer):
    audience_display = serializers.CharField(
        source="get_audience_display", read_only=True
    )
    issue_count = serializers.IntegerField(source="issues.count", read_only=True)
    available_tokens = serializers.SerializerMethodField()
    layout_version = serializers.PrimaryKeyRelatedField(
        queryset=CertificateLayoutVersion.objects.select_related("layout"), allow_null=True,
        required=False,
    )
    layout = serializers.SerializerMethodField()

    class Meta:
        model = CertificateTemplate
        fields = (
            "id", "name", "audience", "audience_display", "body", "left_header",
            "center_header", "right_header", "left_footer", "center_footer",
            "right_footer", "background_image", "header_height_mm",
            "content_height_mm", "footer_height_mm", "content_width_mm",
            "include_photo", "photo_height_mm", "is_active", "issue_count",
            "available_tokens", "design", "design_title", "layout_version", "layout",
            "status", "status_display", "last_event",
        )
        # Status and retirement change only through the review actions.
        read_only_fields = ("is_active", "status")

    def get_layout(self, obj) -> dict | None:
        """The pinned layout version, and whether the layout has moved on since."""
        version = obj.layout_version
        if version is None:
            return None
        latest = version.layout.versions.order_by("-number").values_list("id", "number").first()
        return {"id": version.layout_id, "name": version.layout.name, "version": version.number,
                "latest_version_id": latest[0], "latest_version": latest[1],
                "page": version.page}

    def get_available_tokens(self, obj) -> dict:
        """So the designer can see what it may use, rather than guessing."""
        return obj.tokens


def _layout_info(version) -> dict | None:
    """The pinned layout version, and whether the layout has moved on since."""
    if version is None:
        return None
    latest = version.layout.versions.order_by("-number").values_list("id", "number").first()
    return {"id": version.layout_id, "name": version.layout.name, "version": version.number,
            "latest_version_id": latest[0], "latest_version": latest[1], "page": version.page}


class IdCardTemplateSerializer(ReviewFieldsMixin, serializers.ModelSerializer):
    audience_display = serializers.CharField(
        source="get_audience_display", read_only=True
    )
    issue_count = serializers.IntegerField(source="issues.count", read_only=True)
    available_fields = serializers.SerializerMethodField()
    layout_version = serializers.PrimaryKeyRelatedField(
        queryset=CertificateLayoutVersion.objects.select_related("layout"), allow_null=True,
        required=False,
    )
    layout = serializers.SerializerMethodField()

    class Meta:
        model = IdCardTemplate
        fields = (
            "id", "name", "audience", "audience_display", "title",
            "visible_fields", "background_image", "signature_image",
            "header_colour", "valid_months", "is_active", "issue_count",
            "available_fields", "design", "layout_version", "layout", "status", "status_display", "last_event",
        )
        read_only_fields = ("is_active", "status")

    def get_layout(self, obj) -> dict | None:
        return _layout_info(obj.layout_version)

    def get_available_fields(self, obj) -> dict:
        """A set, not nine boolean columns."""
        from apps.certificates.models import ID_CARD_FIELDS

        return ID_CARD_FIELDS

    def validate_header_colour(self, value):
        import re
        if not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", value):
            raise serializers.ValidationError("Use a hex colour such as #0466c1.")
        return value


class IssuedDocumentSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    recipient_name = serializers.CharField(read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    template_name = serializers.SerializerMethodField()
    issued_by_name = serializers.CharField(
        source="issued_by.username", read_only=True
    )
    #: Derived from the dates — there is no flag.
    is_valid = serializers.BooleanField(read_only=True)
    has_artwork = serializers.SerializerMethodField()

    class Meta:
        model = IssuedDocument
        fields = (
            "id", "serial", "kind", "kind_display", "learner", "staff",
            "recipient_name", "admission_no", "certificate_template",
            "id_card_template", "template_name", "issued_on", "issued_by",
            "issued_by_name", "rendered_body", "rendered_design", "valid_until", "revoked_on",
            "revoked_reason", "note", "is_valid", "verification_token",
            "has_artwork", "artwork_sha256",
        )
        # Everything about the issue is the service's business.
        read_only_fields = fields

    def get_has_artwork(self, obj) -> bool:
        return bool(obj.rendered_svg)

    def get_template_name(self, obj) -> str:
        template = obj.certificate_template or obj.id_card_template
        return template.name if template else ""


class IssueDocumentSerializer(serializers.Serializer):
    template = serializers.IntegerField()
    learner = serializers.IntegerField(required=False, allow_null=True)
    staff = serializers.IntegerField(required=False, allow_null=True)
    issued_on = serializers.DateField(required=False)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    #: Sent by the client once per issue attempt; a retry with the same key
    #: returns the document already issued instead of issuing it twice.
    request_key = serializers.RegexField(
        r"^[A-Za-z0-9_-]{8,64}$", required=False, allow_null=True
    )

    def validate(self, attrs):
        if bool(attrs.get("learner")) == bool(attrs.get("staff")):
            raise serializers.ValidationError(
                "Give either a learner or a staff member, not both."
            )
        return attrs


class IssueBatchSerializer(serializers.Serializer):
    template = serializers.IntegerField()
    learners = serializers.ListField(child=serializers.IntegerField(), min_length=1)
    issued_on = serializers.DateField(required=False)


class RevokeDocumentSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=400)
    revoked_on = serializers.DateField(required=False)


class PreviewSerializer(serializers.Serializer):
    """Render a template for one recipient without issuing anything."""

    template = serializers.IntegerField()
    learner = serializers.IntegerField(required=False, allow_null=True)
    staff = serializers.IntegerField(required=False, allow_null=True)


class PreviewResultSerializer(serializers.Serializer):
    body = serializers.CharField()
    svg = serializers.CharField(required=False)
    warnings = serializers.ListField(child=serializers.CharField(), required=False)
    #: The warnings as sentences, for the person issuing.
    notes = serializers.ListField(child=serializers.CharField(), required=False)


class CardPreviewResultSerializer(serializers.Serializer):
    body = serializers.CharField()
    front = serializers.CharField(required=False)
    back = serializers.CharField(required=False)
    width_mm = serializers.FloatField(required=False)
    height_mm = serializers.FloatField(required=False)
    notes = serializers.ListField(child=serializers.CharField(), required=False)


class ArtworkSerializer(serializers.Serializer):
    front = serializers.CharField()
    back = serializers.CharField(allow_blank=True)
    width_mm = serializers.FloatField()
    height_mm = serializers.FloatField()
    sha256 = serializers.CharField()


class VerificationResultSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=("valid", "revoked", "expired"))
    kind = serializers.CharField()
    title = serializers.CharField()
    serial = serializers.CharField()
    issued_on = serializers.DateField()
    valid_until = serializers.DateField(allow_null=True)
    revoked_on = serializers.DateField(allow_null=True)
    holder_initials = serializers.CharField()
    school = serializers.CharField()


# ------------------------------------------------------- report response shapes


class IssueRegisterRowSerializer(serializers.Serializer):
    document = serializers.IntegerField()
    serial = serializers.CharField()
    kind = serializers.CharField()
    kind_display = serializers.CharField()
    recipient = serializers.CharField()
    admission_no = serializers.CharField()
    template = serializers.CharField()
    issued_on = serializers.DateField()
    issued_by = serializers.CharField()
    valid_until = serializers.DateField(allow_null=True)
    is_valid = serializers.BooleanField()
    revoked_on = serializers.DateField(allow_null=True)


class ExpiringCardRowSerializer(serializers.Serializer):
    document = serializers.IntegerField()
    serial = serializers.CharField()
    recipient = serializers.CharField()
    admission_no = serializers.CharField()
    template = serializers.CharField()
    valid_until = serializers.DateField()
    days_left = serializers.IntegerField()
    has_lapsed = serializers.BooleanField()


class LearnerDocumentRowSerializer(serializers.Serializer):
    document = serializers.IntegerField()
    serial = serializers.CharField()
    kind = serializers.CharField()
    kind_display = serializers.CharField()
    template = serializers.CharField()
    issued_on = serializers.DateField()
    valid_until = serializers.DateField(allow_null=True)
    is_valid = serializers.BooleanField()
    revoked_on = serializers.DateField(allow_null=True)
    revoked_reason = serializers.CharField()


class LayoutVersionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, default="")
    template_count = serializers.SerializerMethodField()

    class Meta:
        model = CertificateLayoutVersion
        fields = ("id", "number", "page", "background", "primary", "accent", "elements", "back_background",
                  "back_elements", "note", "engine_revision", "created_by_name", "created_at", "template_count")
        read_only_fields = fields

    def get_template_count(self, obj) -> int:
        return obj.templates.count() + obj.card_templates.count()


class LayoutVersionSummarySerializer(LayoutVersionSerializer):
    class Meta(LayoutVersionSerializer.Meta):
        fields = ("id", "number", "page", "note", "created_by_name", "created_at", "template_count")
        read_only_fields = fields


class CertificateLayoutSerializer(serializers.ModelSerializer):
    latest = serializers.SerializerMethodField()
    version_count = serializers.IntegerField(source="versions.count", read_only=True)
    template_count = serializers.SerializerMethodField()

    class Meta:
        model = CertificateLayout
        fields = ("id", "name", "description", "kind", "is_archived", "latest", "version_count",
                  "template_count", "created_at", "updated_at")
        read_only_fields = ("kind", "is_archived", "created_at", "updated_at")

    def get_latest(self, obj) -> dict | None:
        version = obj.latest_version
        return LayoutVersionSerializer(version).data if version else None

    def get_template_count(self, obj) -> int:
        return (CertificateTemplate.objects.filter(layout_version__layout=obj).count()
                + IdCardTemplate.objects.filter(layout_version__layout=obj).count())


class CreateLayoutSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    description = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    #: "design:<pack key>", "frame-landscape", "frame-portrait", "blank-landscape" or "blank-portrait".
    start = serializers.CharField(max_length=60)


class LayoutDataSerializer(serializers.Serializer):
    """Shape only; `layouts.validate_layout` does the real checking."""

    page = serializers.CharField(max_length=20)
    background = serializers.CharField(max_length=60)
    primary = serializers.CharField(max_length=7)
    accent = serializers.CharField(max_length=7)
    elements = serializers.ListField(child=serializers.DictField(), max_length=60)
    back_background = serializers.CharField(max_length=60, required=False, allow_blank=True, default="")
    back_elements = serializers.ListField(child=serializers.DictField(), max_length=60, required=False,
                                          default=list)


class SaveLayoutVersionSerializer(LayoutDataSerializer):
    note = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class LayoutPreviewSerializer(LayoutDataSerializer):
    stress = serializers.BooleanField(required=False, default=False)
    title = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    wording = serializers.CharField(max_length=600, required=False, allow_blank=True, default="")


class DuplicateLayoutSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)


class RestoreLayoutVersionSerializer(serializers.Serializer):
    number = serializers.IntegerField(min_value=1)


class SignatorySerializer(serializers.ModelSerializer):
    """The signature comes back as a data URI, only to users with access."""

    signature = serializers.SerializerMethodField()
    layout_count = serializers.SerializerMethodField()

    class Meta:
        model = Signatory
        fields = ("id", "name", "title", "is_active", "width_px", "height_px", "signature", "layout_count",
                  "created_at", "updated_at")
        read_only_fields = fields

    def get_signature(self, obj) -> str:
        from apps.certificates.branding import png_data_uri

        return png_data_uri(bytes(obj.signature_png))

    def get_layout_count(self, obj) -> int:
        from apps.certificates.services.signatory_service import layouts_using

        return len(layouts_using(obj))


class SignatoryWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120, required=False)
    title = serializers.CharField(max_length=120, required=False)
    is_active = serializers.BooleanField(required=False)
    signature = serializers.FileField(required=False)
