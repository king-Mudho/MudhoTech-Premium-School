from django.contrib import admin

from .models import Item, ItemCategory, ItemIssue, StockMovement, Store


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "category", "unit_cost", "reorder_level")
    list_filter = ("category", "is_active")
    search_fields = ("code", "name")


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("item", "store", "kind", "quantity", "moved_on")
    list_filter = ("kind", "store")
    date_hierarchy = "moved_on"


admin.site.register([ItemCategory, Store, ItemIssue])
