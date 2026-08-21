from django.contrib import admin

from apps.uniforms.models import (
    SaleAllocation,
    UniformPayment,
    UniformProduct,
    UniformSale,
    UniformSaleLine,
    UniformVariant,
)


class UniformVariantInline(admin.TabularInline):
    model = UniformVariant
    extra = 0
    fields = ("size", "colour", "style", "gender", "selling_price", "is_active")


@admin.register(UniformProduct)
class UniformProductAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")
    inlines = [UniformVariantInline]


@admin.register(UniformVariant)
class UniformVariantAdmin(admin.ModelAdmin):
    list_display = ("product", "size", "colour", "gender", "selling_price", "is_active")
    list_filter = ("gender", "is_active")
    search_fields = ("product__code", "product__name", "item__code")


class UniformSaleLineInline(admin.TabularInline):
    model = UniformSaleLine
    extra = 0
    readonly_fields = ("line_total", "unit_cost")


@admin.register(UniformSale)
class UniformSaleAdmin(admin.ModelAdmin):
    list_display = ("number", "sold_on", "learner", "status", "total", "amount_paid")
    list_filter = ("status", "store")
    search_fields = ("number", "customer_name")
    readonly_fields = ("subtotal", "discount_total", "total", "amount_paid")
    inlines = [UniformSaleLineInline]


class SaleAllocationInline(admin.TabularInline):
    model = SaleAllocation
    extra = 0


@admin.register(UniformPayment)
class UniformPaymentAdmin(admin.ModelAdmin):
    list_display = ("number", "received_on", "learner", "amount", "method")
    list_filter = ("method",)
    search_fields = ("number", "reference")
    inlines = [SaleAllocationInline]
