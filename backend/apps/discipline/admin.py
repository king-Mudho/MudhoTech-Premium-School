from django.contrib import admin

from apps.discipline.models import (
    Incident,
    IncidentAction,
    IncidentCategory,
    IncidentType,
)


class IncidentTypeInline(admin.TabularInline):
    model = IncidentType
    extra = 0
    fields = ("name", "default_severity", "is_active")


@admin.register(IncidentCategory)
class IncidentCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    search_fields = ("name",)
    inlines = [IncidentTypeInline]


@admin.register(IncidentType)
class IncidentTypeAdmin(admin.ModelAdmin):
    list_display = ("category", "name", "default_severity", "is_active")
    list_filter = ("category", "default_severity", "is_active")
    search_fields = ("name",)


class IncidentActionInline(admin.TabularInline):
    model = IncidentAction
    extra = 0
    fields = ("taken_on", "action", "taken_by")


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = (
        "reference", "learner", "incident_type", "severity", "occurred_on", "status",
    )
    list_filter = ("severity", "status", "incident_type__category")
    search_fields = ("reference", "learner__admission_no", "learner__last_name")
    date_hierarchy = "occurred_on"
    readonly_fields = ("reference",)
    inlines = [IncidentActionInline]
