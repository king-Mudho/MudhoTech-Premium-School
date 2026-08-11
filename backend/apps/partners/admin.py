from django.contrib import admin

from .models import (
    Partner,
    PartnerInvoice,
    PartnerInvoiceLine,
    PartnerSettlement,
    SettlementAllocation,
)


class LineInline(admin.TabularInline):
    model = PartnerInvoiceLine
    extra = 0


@admin.register(PartnerInvoice)
class PartnerInvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "kind", "partner", "invoice_date", "total", "status")
    list_filter = ("kind", "status")
    search_fields = ("number", "partner__name", "partner_reference")
    date_hierarchy = "invoice_date"
    inlines = [LineInline]


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_customer", "is_supplier", "is_active")
    list_filter = ("is_customer", "is_supplier", "is_active")
    search_fields = ("code", "name", "email")


admin.site.register([PartnerSettlement, SettlementAllocation])
