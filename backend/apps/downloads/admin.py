from django.contrib import admin

from apps.downloads.models import (
    Download,
    DownloadAccess,
    DownloadCategory,
    DownloadClassSection,
    DownloadRole,
)


@admin.register(DownloadCategory)
class DownloadCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "sequence", "is_active")
    search_fields = ("name",)


class RoleInline(admin.TabularInline):
    model = DownloadRole
    extra = 0


class ClassSectionInline(admin.TabularInline):
    model = DownloadClassSection
    extra = 0


@admin.register(Download)
class DownloadAdmin(admin.ModelAdmin):
    list_display = (
        "title", "category", "visibility", "download_count", "is_active",
    )
    list_filter = ("category", "visibility", "is_active")
    search_fields = ("title", "original_name")
    readonly_fields = ("size_bytes", "content_type", "download_count", "uploaded_by")
    inlines = [RoleInline, ClassSectionInline]


@admin.register(DownloadAccess)
class DownloadAccessAdmin(admin.ModelAdmin):
    """Append-only: readable here, never editable."""

    list_display = ("accessed_at", "user", "download")
    search_fields = ("download__title", "user__username")
    date_hierarchy = "accessed_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
