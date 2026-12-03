from django.contrib import admin
from django.core.exceptions import PermissionDenied

from .services import payment_service
from .services.invoicing_service import BillingError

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

    def has_add_permission(self, request, obj=None):
        # Allocations must go through the validated billing services.
        return False

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return obj is None and super().has_delete_permission(request, obj)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("number", "learner", "received_on", "amount", "method")
    list_filter = ("method", "received_on")
    search_fields = ("number", "reference")
    inlines = [PaymentAllocationInline]

    def has_add_permission(self, request):
        # Receipt creation must use the billing service for numbering,
        # ledger posting and allocation validation.
        return False

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return super().get_readonly_fields(request, obj)
        return tuple(field.name for field in self.model._meta.fields if field.name != "note")

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (obj is None or not payment_service.payment_has_dependencies(obj))

    def delete_model(self, request, obj):
        try:
            payment_service.delete_unlinked_payment(payment=obj, user=request.user)
        except BillingError as exc:
            raise PermissionDenied(exc.message) from exc

    def get_actions(self, request):
        actions = super().get_actions(request)
        # Django's default bulk action bypasses per-object delete checks.
        actions.pop("delete_selected", None)
        return actions


admin.site.register(FeeCategory)
admin.site.register(FeeType)
admin.site.register(Discount)
