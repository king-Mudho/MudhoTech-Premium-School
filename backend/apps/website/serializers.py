from rest_framework import serializers

from apps.website.models import (
    ContactKind,
    ContactMessage,
    MenuItem,
    Page,
    Post,
    PostImage,
    WebsiteSettings,
)


# --------------------------------------------------------------- public shapes
#
# ★ These are the only serializers an anonymous caller ever sees, and they carry
# nothing but website content. Legacy's `Front_Controller` loaded
# `getSchoolDetail()` on every public request, and that query explicitly selects
# `bank_details1`, `bank_details2` and `bank_details3`.


class PublicPageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Page
        fields = (
            "title", "slug", "body", "show_sidebar", "meta_title",
            "meta_description", "publish_from",
        )
        read_only_fields = fields


class PublicPostImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PostImage
        fields = ("image", "caption", "sequence")
        read_only_fields = fields


class PublicPostSerializer(serializers.ModelSerializer):
    images = PublicPostImageSerializer(many=True, read_only=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = Post
        fields = (
            "kind", "kind_display", "title", "slug", "summary", "body",
            "feature_image", "event_starts_on", "event_ends_on", "location",
            "is_featured", "publish_from", "images",
        )
        read_only_fields = fields


class PublicSettingsSerializer(serializers.ModelSerializer):
    """Only what a visitor should see. No school settings, no bank details."""

    class Meta:
        model = WebsiteSettings
        fields = (
            "site_name", "tagline", "logo", "contact_email", "contact_phone",
            "address", "facebook_url", "twitter_url", "instagram_url",
            "youtube_url", "footer_text",
        )
        read_only_fields = fields


class ContactSubmissionSerializer(serializers.Serializer):
    """What the public form accepts. Nothing here reaches a staff register."""

    kind = serializers.ChoiceField(
        choices=ContactKind.choices, required=False, default=ContactKind.ENQUIRY
    )
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    phone = serializers.CharField(
        max_length=30, required=False, allow_blank=True, default=""
    )
    subject = serializers.CharField(
        max_length=200, required=False, allow_blank=True, default=""
    )
    message = serializers.CharField()


# ---------------------------------------------------------------- admin shapes


class PageSerializer(serializers.ModelSerializer):
    is_live = serializers.BooleanField(read_only=True)
    state_display = serializers.CharField(source="get_state_display", read_only=True)

    class Meta:
        model = Page
        fields = (
            "id", "title", "slug", "body", "is_home", "show_sidebar",
            "meta_title", "meta_description", "state", "state_display",
            "publish_from", "publish_until", "is_live", "created_at",
        )
        # ★ State moves through the service, never by a PATCH — publishing is an
        # act, and the public reader honours it.
        read_only_fields = ("state", "is_home", "created_at")


class PostImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PostImage
        fields = ("id", "post", "image", "caption", "sequence")
        read_only_fields = ("id",)


class PostSerializer(serializers.ModelSerializer):
    images = PostImageSerializer(many=True, read_only=True)
    is_live = serializers.BooleanField(read_only=True)
    state_display = serializers.CharField(source="get_state_display", read_only=True)

    class Meta:
        model = Post
        fields = (
            "id", "kind", "title", "slug", "summary", "body", "feature_image",
            "event_starts_on", "event_ends_on", "location", "is_featured",
            "state", "state_display", "publish_from", "publish_until",
            "is_live", "images", "created_at",
        )
        read_only_fields = ("state", "created_at")


class MenuItemSerializer(serializers.ModelSerializer):
    page_title = serializers.CharField(source="page.title", read_only=True, default=None)

    class Meta:
        model = MenuItem
        fields = (
            "id", "label", "page", "page_title", "external_url", "parent",
            "sequence", "opens_in_new_tab", "is_active",
        )
        read_only_fields = ("id",)


class ContactMessageSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    handled_by_name = serializers.CharField(
        source="handled_by.username", read_only=True, default=None
    )

    class Meta:
        model = ContactMessage
        fields = (
            "id", "kind", "kind_display", "name", "email", "phone", "subject",
            "message", "status", "status_display", "ip_address",
            "handled_by", "handled_by_name", "handled_at", "enquiry",
            "complaint", "created_at",
        )
        read_only_fields = fields


class AcceptContactSerializer(serializers.Serializer):
    class_level = serializers.IntegerField(required=False, allow_null=True)


class WebsiteSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebsiteSettings
        fields = (
            "id", "is_live", "site_name", "tagline", "logo", "contact_email",
            "contact_phone", "address", "facebook_url", "twitter_url",
            "instagram_url", "youtube_url", "footer_text",
            "contact_rate_limit_per_hour",
        )
        read_only_fields = ("id",)


class MenuNodeSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    label = serializers.CharField()
    url = serializers.CharField()
    opens_in_new_tab = serializers.BooleanField()
    children = serializers.ListField(child=serializers.DictField(), required=False)
