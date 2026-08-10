from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AccountTypeViewSet,
    AccountViewSet,
    BalanceSheetView,
    BankReconciliationViewSet,
    CashBookView,
    FinanceSettingsView,
    FiscalPeriodViewSet,
    GeneralLedgerView,
    GLIntegrityView,
    IncomeStatementView,
    JournalEntryViewSet,
    TrialBalanceView,
)

app_name = "finance"

router = DefaultRouter()
router.register("account-types", AccountTypeViewSet, basename="account-type")
router.register("accounts", AccountViewSet, basename="account")
router.register("periods", FiscalPeriodViewSet, basename="period")
router.register("entries", JournalEntryViewSet, basename="entry")
router.register(
    "reconciliations", BankReconciliationViewSet, basename="reconciliation"
)

urlpatterns = [
    path("trial-balance/", TrialBalanceView.as_view(), name="trial-balance"),
    path("ledger/", GeneralLedgerView.as_view(), name="ledger"),
    path("cash-book/", CashBookView.as_view(), name="cash-book"),
    path("income-statement/", IncomeStatementView.as_view(), name="income-statement"),
    path("balance-sheet/", BalanceSheetView.as_view(), name="balance-sheet"),
    path("gl-integrity/", GLIntegrityView.as_view(), name="gl-integrity"),
    path("settings/", FinanceSettingsView.as_view(), name="settings"),
    path("", include(router.urls)),
]
