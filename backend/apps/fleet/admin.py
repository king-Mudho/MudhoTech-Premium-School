from django.contrib import admin

from .models import OdometerReading, Vehicle


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("registration", "make", "model", "status", "cost_centre")
    list_filter = ("status",)
    search_fields = ("registration", "make", "model")


admin.site.register(OdometerReading)
