from django.contrib import admin

from .models import (
    Discount,
    FeeCategory,
    FeeStructure,
    FeeStructureLine,
    FeeType,
    Invoice,
    InvoiceDiscount,
    InvoiceLine,
    Payment,
    PaymentAllocation,
)


class FeeStructureLineInline(admin.TabularInline):
    model = FeeStructureLine
    extra = 0


@admin.register(FeeStructure)
class FeeStructureAdmin(admin.ModelAdmin):
    list_display = ("name", "term", "class_level", "is_active")
    list_filter = ("academic_year", "term", "is_active")
    inlines = [FeeStructureLineInline]


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


class InvoiceDiscountInline(admin.TabularInline):
    model = InvoiceDiscount
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "enrolment", "term", "total", "status")
    list_filter = ("academic_year", "term", "status")
    search_fields = ("number",)
    inlines = [InvoiceLineInline, InvoiceDiscountInline]


class PaymentAllocationInline(admin.TabularInline):
    model = PaymentAllocation
    extra = 0


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("number", "learner", "received_on", "amount", "method")
    list_filter = ("method", "received_on")
    search_fields = ("number", "reference")
    inlines = [PaymentAllocationInline]


admin.site.register(FeeCategory)
admin.site.register(FeeType)
admin.site.register(Discount)
