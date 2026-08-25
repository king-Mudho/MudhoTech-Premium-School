from django.contrib import admin

from apps.certificates.models import (
    CertificateTemplate,
    IdCardTemplate,
    IssuedDocument,
)


@admin.register(CertificateTemplate)
class CertificateTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "audience", "include_photo", "is_active")
    list_filter = ("audience", "is_active")
    search_fields = ("name",)


@admin.register(IdCardTemplate)
class IdCardTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "audience", "valid_months", "is_active")
    list_filter = ("audience", "is_active")
    search_fields = ("name", "title")


@admin.register(IssuedDocument)
class IssuedDocumentAdmin(admin.ModelAdmin):
    """The record of what was handed over. Read-only here."""

    list_display = ("serial", "kind", "recipient_name", "issued_on", "revoked_on")
    list_filter = ("kind",)
    search_fields = ("serial", "learner__admission_no", "learner__last_name")
    date_hierarchy = "issued_on"
    readonly_fields = ("serial", "rendered_body", "issued_by")

    def has_delete_permission(self, request, obj=None):
        return False
