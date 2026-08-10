from django.contrib import admin

from .models import (
    Asset,
    AssetCategory,
    AssetDisposal,
    DepreciationCharge,
    DepreciationMethod,
    DepreciationRun,
)


class DepreciationChargeInline(admin.TabularInline):
    model = DepreciationCharge
    extra = 0


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "category", "cost", "status", "purchase_date")
    list_filter = ("status", "category")
    search_fields = ("code", "name", "serial_number")
    date_hierarchy = "purchase_date"


@admin.register(DepreciationRun)
class DepreciationRunAdmin(admin.ModelAdmin):
    list_display = ("period_start", "period_end", "status", "posted_at")
    list_filter = ("status",)
    inlines = [DepreciationChargeInline]


admin.site.register([AssetCategory, DepreciationMethod, AssetDisposal])
