from django.contrib import admin

from apps.transport.models import (
    Route,
    TransportAllocation,
    TransportCharge,
    VehicleAssignment,
)


class VehicleAssignmentInline(admin.TabularInline):
    model = VehicleAssignment
    extra = 0
    fields = ("vehicle", "effective_from", "effective_to", "note")


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "fare", "distance_km", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "title")
    inlines = [VehicleAssignmentInline]


@admin.register(VehicleAssignment)
class VehicleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("route", "vehicle", "effective_from", "effective_to")
    list_filter = ("route",)
    search_fields = ("vehicle__registration",)


class TransportChargeInline(admin.TabularInline):
    model = TransportCharge
    extra = 0
    readonly_fields = ("invoice_line", "amount")


@admin.register(TransportAllocation)
class TransportAllocationAdmin(admin.ModelAdmin):
    list_display = ("learner", "route", "fare", "started_on", "ended_on")
    list_filter = ("route", "academic_year")
    search_fields = ("learner__admission_no", "learner__last_name", "pickup_point")
    date_hierarchy = "started_on"
    readonly_fields = ("fare",)
    inlines = [TransportChargeInline]
