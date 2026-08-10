from django.contrib import admin

from .models import (
    Account,
    AccountType,
    BankReconciliation,
    FinanceSettings,
    FiscalPeriod,
    JournalEntry,
    JournalLine,
)


class JournalLineInline(admin.TabularInline):
    model = JournalLine
    extra = 0


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ("number", "entry_date", "narration", "status", "source")
    list_filter = ("status", "source", "period")
    search_fields = ("number", "narration", "reference")
    date_hierarchy = "entry_date"
    inlines = [JournalLineInline]


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "type", "is_cash_account", "is_bank_account", "is_active")
    list_filter = ("type__account_class", "is_cash_account", "is_active")
    search_fields = ("code", "name")


admin.site.register([AccountType, FiscalPeriod, BankReconciliation, FinanceSettings])
