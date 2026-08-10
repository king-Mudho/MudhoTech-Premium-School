from django.contrib import admin

from .models import ExchangeRate


@admin.register(ExchangeRate)
class ExchangeRateAdmin(admin.ModelAdmin):
    list_display = ("currency", "rate", "effective_from", "source")
    list_filter = ("currency", "source")
    date_hierarchy = "effective_from"
    search_fields = ("currency__code", "note")
