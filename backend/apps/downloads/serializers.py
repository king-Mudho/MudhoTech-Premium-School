from django.urls import reverse
from rest_framework import serializers

from apps.downloads.models import (
    Download,
    DownloadAccess,
    DownloadCategory,
    Visibility,
)


class DownloadCategorySerializer(serializers.ModelSerializer):
    download_count = serializers.IntegerField(
        source="downloads.count", read_only=True
    )

    class Meta:
        model = DownloadCategory
        fields = (
            "id", "name", "description", "sequence", "is_active", "download_count",
        )


class DownloadSerializer(serializers.ModelSerializer):
    # Do not expose storage URLs, which can bypass access checks if the media
    # directory is published by a web server. Keep the existing field name for
    # clients, but route it through the permission-checked fetch action.
    file = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="category.name", read_only=True)
    visibility_display = serializers.CharField(
        source="get_visibility_display", read_only=True
    )
    uploaded_by_name = serializers.CharField(
        source="uploaded_by.username", read_only=True
    )
    shared_with_roles = serializers.SerializerMethodField()
    shared_with_class_sections = serializers.SerializerMethodField()
    #: Derived from the dates — legacy had `is_active varchar(255)` and nothing
    #: that read it.
    is_available = serializers.BooleanField(read_only=True)

    class Meta:
        model = Download
        fields = (
            "id", "title", "category", "category_name", "visibility",
            "visibility_display", "file", "original_name", "size_bytes",
            "content_type", "note", "available_from", "available_until",
            "is_active", "uploaded_by", "uploaded_by_name", "download_count",
            "shared_with_roles", "shared_with_class_sections", "is_available",
        )
        # Everything about the file itself is set at upload by the service.
        read_only_fields = (
            "file", "original_name", "size_bytes", "content_type", "uploaded_by",
            "download_count", "is_active",
        )

    def get_shared_with_roles(self, obj) -> list:
        return [link.role.name for link in obj.shared_roles.select_related("role")]

    def get_file(self, obj) -> str:
        path = reverse("v1:downloads:file-fetch", args=[obj.pk])
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def get_shared_with_class_sections(self, obj) -> list:
        return [
            str(link.class_section)
            for link in obj.shared_class_sections.select_related(
                "class_section__class_level", "class_section__section"
            )
        ]


class ShareDownloadSerializer(serializers.Serializer):
    """
    Uploading. `visibility` is a defined choice — legacy stored `'Yes'` in a
    `varchar(10)` and compared it against `'yes'`.
    """

    title = serializers.CharField(max_length=200)
    category = serializers.IntegerField()
    file = serializers.FileField()
    visibility = serializers.ChoiceField(
        choices=Visibility.choices, required=False, default=Visibility.ROLES
    )
    roles = serializers.ListField(
        child=serializers.IntegerField(), required=False, default=list
    )
    class_sections = serializers.ListField(
        child=serializers.IntegerField(), required=False, default=list
    )
    note = serializers.CharField(required=False, allow_blank=True, default="")
    available_from = serializers.DateField(required=False, allow_null=True)
    available_until = serializers.DateField(required=False, allow_null=True)


class DownloadAccessSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    title = serializers.CharField(source="download.title", read_only=True)

    class Meta:
        model = DownloadAccess
        fields = ("id", "download", "title", "user", "username", "accessed_at")
        read_only_fields = fields


# ------------------------------------------------------- report response shapes


class UsageRowSerializer(serializers.Serializer):
    download = serializers.IntegerField()
    title = serializers.CharField()
    category = serializers.CharField()
    visibility = serializers.CharField()
    visibility_display = serializers.CharField()
    size_bytes = serializers.IntegerField()
    uploaded_by = serializers.CharField()
    shared_on = serializers.DateField()
    fetches = serializers.IntegerField()
    people = serializers.IntegerField()
    is_available = serializers.BooleanField()


class NeverFetchedRowSerializer(serializers.Serializer):
    download = serializers.IntegerField()
    title = serializers.CharField()
    category = serializers.CharField()
    shared_on = serializers.DateField()
    days_since = serializers.IntegerField()
