from django.contrib import admin

from apps.medical.models import (
    AllergyType,
    MedicalAccessLog,
    MedicalAlert,
    MedicalPractitioner,
    MedicalRecord,
)


@admin.register(MedicalPractitioner)
class MedicalPractitionerAdmin(admin.ModelAdmin):
    list_display = ("name", "practice_name", "phone", "is_active")
    search_fields = ("name", "practice_name")


@admin.register(AllergyType)
class AllergyTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    search_fields = ("name",)


@admin.register(MedicalAlert)
class MedicalAlertAdmin(admin.ModelAdmin):
    list_display = ("learner", "kind", "severity", "summary", "is_active")
    list_filter = ("kind", "severity", "is_active")
    search_fields = ("learner__admission_no", "learner__last_name", "summary")


@admin.register(MedicalRecord)
class MedicalRecordAdmin(admin.ModelAdmin):
    list_display = ("learner", "condition", "recorded_on", "follow_up_on")
    list_filter = ("practitioner",)
    search_fields = ("learner__admission_no", "learner__last_name", "condition")
    date_hierarchy = "recorded_on"


@admin.register(MedicalAccessLog)
class MedicalAccessLogAdmin(admin.ModelAdmin):
    """Append-only: readable here, never editable."""

    list_display = ("accessed_at", "user", "learner", "action")
    list_filter = ("action",)
    search_fields = ("learner__admission_no", "user__username")
    date_hierarchy = "accessed_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
