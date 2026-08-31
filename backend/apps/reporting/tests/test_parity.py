"""
Functional parity — General / Fixed-Assets / Financial Reports.

Three defects define this module.

★ **All seven "Fixed Assets Reports" menu entries are broken, in two different
ways.** The sidebar links seven `Fixedassetsreports` methods:

    book, tax, asset_impairments, asset_listings,
    asset_type_listing, depreciation_method_listing, physical_location_listing

The controller defines **four**. The last three have no method and no view file,
so they are plain 404s reached from the menu. And the four that exist are the
**balance sheet view, copy-pasted** — `book.php`, `tax.php`,
`asset_impairments.php` and `asset_listings.php` are `balanceshe.php` with three
lines changed (a page heading, a box title, a form action) — fed **no data at
all** by a controller that handles no POST, so they render a balance-sheet
skeleton over undefined variables.

★ **Not one of the four financial statements has a permission check.**

    Balancesheet.php        0 checks / 4 methods
    Fixedassetsreports.php  0 checks / 5 methods
    Report.php              0 checks / 11 methods
    Trialbalance.php        2 checks / 6 methods
    Incomestatement.php     2 checks / 6 methods
    Cashflowstatement.php   2 checks / 5 methods

The two checks in the last three are not on the statements. They sit on
`studentacademicreport()` and `printBalanceFeesByGroup()` — methods copy-pasted
from the balance-fees report into all three controllers and gated by
`balance_fees_report`. `searchtrialbalance()`, `searchstatement()` and
`searchcashflows()` are unguarded.

★ **The statements are computed in view files, from operational tables, and
never checked against anything.** `trialbal.php` (1,400 lines, 12 raw DB
queries), `balanceshe.php` (1,058 lines), `incomestate.php` (951 lines, 9
queries), `accounttrans.php` (770 lines, 17 queries). The trial balance
accumulates a debit total and a credit total, prints them side by side, and
never compares them.

Each test states the decision — Preserve, Improve or Deprecate — and proves the
decision, not the legacy behaviour.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.fields import ZERO
from apps.reporting.services import (
    asset_listing_service,
    catalogue_service,
    cashflow_service,
    statement_service,
)

pytestmark = pytest.mark.django_db

BASE = "/api/v1/reports"


# ------------------------------------------------- ★ the broken menu entries


def test_parity_no_catalogue_entry_points_at_a_missing_endpoint():
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    Legacy's sidebar linked seven `Fixedassetsreports` methods to a controller
    that defined four. `asset_type_listing`, `depreciation_method_listing` and
    `physical_location_listing` had no method and no view: three 404s reachable
    from the menu, with nothing in the codebase able to notice.

    Here the catalogue resolves every route, and this test is that check.
    """
    broken = catalogue_service.broken_entries()

    assert broken == [], ", ".join(report.key for report in broken)


def test_parity_the_three_missing_listings_now_exist(admin_client, desk):
    """
    ★ **Improve** MKS. The three dead menu entries named real reports a school
    wants. They are one endpoint with a `group_by`, not three copy-pasted files.
    """
    for group_by in ("category", "method", "location"):
        response = admin_client.get(
            f"{BASE}/asset-listings/?group_by={group_by}"
        )
        assert response.status_code == 200, group_by
        assert response.json()["total_assets"] == 1


def test_parity_a_fixed_asset_report_is_not_the_balance_sheet(admin_client, desk):
    """
    ★ **Deprecate** MKS. `book.php`, `tax.php`, `asset_impairments.php` and
    `asset_listings.php` are `balanceshe.php` copy-pasted, differing in three
    lines: a page heading, a box title and a form action.

    An asset listing here returns assets, not a balance sheet.
    """
    body = admin_client.get(f"{BASE}/asset-listings/").json()

    assert "groups" in body
    assert body["groups"][0]["rows"][0]["code"] == "FA-0001"
    # None of the balance sheet's shape is present.
    for key in ("total_liabilities", "total_equity", "retained_surplus"):
        assert key not in body


def test_parity_a_report_endpoint_is_fed_its_data(admin_client, desk):
    """
    ★ **Deprecate** MKS. `Fixedassetsreports::book()` sets a menu key and a
    title, loads a view, and passes **no data**. Every one of its four methods
    is the same five lines with a different view path, and all four set
    `$data['title'] = 'Search Financial'`.
    """
    body = admin_client.get(f"{BASE}/asset-listings/").json()

    assert body["total_assets"] == 1
    assert body["total_cost"] == "1000.0000"


# ------------------------------------------------- ★ the missing permissions


def test_parity_the_cash_flow_is_permissioned(teacher_client, accountant_client,
                                              chart, period):
    """
    ★ **Deprecate** MKS. `Cashflowstatement::searchcashflows()` has **no
    permission check**. The controller's only two `hasPrivilege` calls sit on
    `studentacademicreport()` and `printBalanceFeesByGroup()` — copy-pasted from
    the balance-fees report and gated by `balance_fees_report`.
    """
    window = "?date_from=2026-01-01&date_to=2026-12-31"

    assert teacher_client.get(f"{BASE}/cash-flow/{window}").status_code == 403
    assert accountant_client.get(f"{BASE}/cash-flow/{window}").status_code == 200


def test_parity_every_reporting_view_declares_a_module():
    """
    ★ **Deprecate** MKS. `Balancesheet.php`, `Fixedassetsreports.php` and
    `Report.php` carry **zero** permission checks between them, across 20
    methods.

    `HasModulePermission` fails closed, so a view that forgot to declare a
    module would deny everyone — but it should not be possible to forget.
    """
    from apps.reporting import views

    for name in (
        "CashFlowView", "StatementPackView", "AssetListingView",
        "AssetImpairmentView",
    ):
        view = getattr(views, name)
        assert view.permission_module, name
        assert view.permission_classes, name


def test_parity_the_catalogue_never_offers_what_it_would_refuse(
    teacher_client, admin_client, chart
):
    """
    ★ **Improve** MKS. Legacy's menu and its controllers disagreed in both
    directions: it offered reports that 404'd, and it offered financial
    statements to everyone because none of them checked anything.
    """
    for group in teacher_client.get(f"{BASE}/").json():
        for row in group["reports"]:
            response = teacher_client.get(row["path"])
            assert response.status_code != 403, row["key"]


# ------------------------------------------- ★ the checks nobody ever made


def test_parity_the_trial_balance_is_checked(admin_client, chart, period, post, d, c):
    """
    ★ **Deprecate** MKS. `trialbal.php` accumulates `$total_debit` and
    `$total_credit` and prints them side by side at lines 993-994. **Nothing
    compares them.**

    It could not have balanced anyway: lines 690 and 804 push derived `$cash`
    and `$inventory` figures onto the debit total, so the two columns were never
    summing the same population.
    """
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    body = admin_client.get(
        f"{BASE}/statements/?date_from=2026-01-01&date_to=2026-12-31"
    ).json()

    check = next(
        c for c in body["checks"] if c["name"] == "The trial balance balances"
    )
    assert check["passed"] is True
    assert check["expected"] == check["actual"]


def test_parity_the_balance_sheet_is_checked(admin_client, chart, period, post, d, c):
    """
    ★ **Deprecate** MKS. `balanceshe.php` computes `$total_assets` and
    `$total_liabilities_and_equity` independently and prints both. Nothing
    compares them either.
    """
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])

    body = admin_client.get(
        f"{BASE}/statements/?date_from=2026-01-01&date_to=2026-12-31"
    ).json()

    check = next(
        c for c in body["checks"] if c["name"] == "The balance sheet balances"
    )
    assert check["passed"] is True


def test_parity_the_surplus_is_computed_once(chart, period, post, d, c):
    """
    ★ **Deprecate** MKS. `Balancesheet::calculate_net_profit()` computes net
    profit in the controller, and `balanceshe.php` computes it again — the
    controller's own comment says "aligned with the view's logic". Two copies of
    the same 130-line calculation, kept in step by hand.

    Here one service computes it and the pack proves the two readers agree.
    """
    post(on=date(2026, 3, 1), lines=[d("1100", 1000), c("4000", 1000)])
    post(on=date(2026, 4, 1), lines=[d("5300", 300), c("1100", 300)])

    pack = statement_service.statement_pack(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )

    assert pack["income_statement"]["surplus"] == Decimal("700.0000")
    assert pack["cash_flow"]["operating"]["surplus"] == Decimal("700.0000")
    check = next(
        c for c in pack["checks"]
        if c["name"] == "The cash flow starts from the income statement's surplus"
    )
    assert check["passed"] is True


def test_parity_the_cash_flow_ties_to_the_cash_accounts(chart, period, post, d, c):
    """
    ★ **Improve** MKS. Legacy's cash flow re-derived movements from fee and
    customer invoices, so it could not be tied back to the ledger the cash sat
    in — there was nothing to tie it to.
    """
    post(on=date(2026, 1, 5), lines=[d("1100", 8000), c("4000", 8000)])
    post(on=date(2026, 2, 1), lines=[d("1500", 5000), c("1100", 5000)])
    post(on=date(2026, 12, 1), lines=[d("5700", 1000), c("1600", 1000)])

    result = cashflow_service.cash_flow_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )

    assert result["reconciles"] is True
    assert result["difference"] == ZERO


# ------------------------------------------- ★ classification by fact, not text


def test_parity_an_account_is_classified_by_a_column_not_a_substring(chart):
    """
    ★ **Deprecate** MKS. Legacy decided what a figure *was* by matching text at
    report time:

        if (stripos($supplier['description'], 'labor') !== false) {
            $total_Labor += $cogs_amount;
        } else {
            $total_Materials += $cogs_amount;
        }

        $name = strtolower(trim($journal['cashbook']));
        if ($name === 'sales returns journal') { ... }

    A supplier line was labour or materials depending on whether its free-text
    description contained the substring "labor" — American spelling only, so
    "labour" fell through to materials. Renaming a cashbook silently stopped
    sales returns being deducted from revenue.

    Here the classification is a column on the account.
    """
    from apps.finance.models import Account

    depreciation = Account.objects.get(code="5700")
    accumulated = Account.objects.get(code="1600")
    ppe = Account.objects.get(code="1500")

    assert depreciation.is_non_cash_charge is True
    assert accumulated.cash_flow_section == "non_cash"
    assert ppe.cash_flow_section == "investing"

    # And renaming an account changes nothing about how it is treated.
    depreciation.name = "Wear and tear"
    depreciation.save()
    assert Account.objects.get(code="5700").is_non_cash_charge is True


def test_parity_a_gl_account_is_not_found_by_hardcoded_row_id(chart):
    """
    ★ **Deprecate** MKS. `incomestate.php` looks its accounts up by primary key,
    from inside the view:

        $this->db->select('*')->from('glledger_account')->where('id', '100');   // Fees
        $this->db->select('*')->from('glledger_account')->where('id', '158');   // Sales
        $this->db->select('*')->from('glledger_account')->where('id', '142');   // Uniforms

    with `'N/A'` fallbacks, so reseeding the chart made the income statement
    degrade silently instead of failing.

    Here accounts are addressed by their **code**, which is unique and
    meaningful, and a missing one is an error rather than an `'N/A'`.
    """
    from apps.finance.models import Account
    from apps.fixedassets.services.impairment_service import (
        IMPAIRMENT_LOSS_ACCOUNT,
    )

    assert IMPAIRMENT_LOSS_ACCOUNT == "5800"
    assert Account.objects.filter(code="5800").exists()
    assert Account._meta.get_field("code").unique


# ------------------------------------------------------- ★ the impairment


def test_parity_impairment_is_computed_rather_than_hardcoded_to_zero(desk):
    """
    ★ **Deprecate** MKS. `$impairements` was hardcoded to `0` and never
    computed, and the report that would have shown it was the balance sheet
    copy-pasted with no data.
    """
    from apps.fixedassets.services import impairment_service

    impairment = impairment_service.impair(
        asset=desk,
        recoverable_amount=Decimal("600"),
        reason="Flood damage",
        impairment_date=date(2026, 6, 30),
    )

    assert impairment.loss == Decimal("400.0000")
    assert impairment.journal_entry is not None
    assert impairment_service.impairment_report()["total_loss"] == Decimal("400.0000")


def test_parity_an_impairment_reaches_the_ledger(desk, chart):
    """
    ★ **Improve** MKS. Legacy posted nothing to the general ledger from the
    fixed-asset module at all, despite `assettypes` carrying `accum_dep` and
    `dep_expenses` as GL account **name strings**.
    """
    from apps.fixedassets.services import impairment_service

    impairment = impairment_service.impair(
        asset=desk,
        recoverable_amount=Decimal("600"),
        reason="Flood damage",
        impairment_date=date(2026, 6, 30),
    )

    codes = {
        line.account.code
        for line in impairment.journal_entry.lines.select_related("account")
    }
    assert codes == {"5800", "1600"}


# -------------------------------------------------- ★ nothing runs in a view


def test_parity_no_report_issues_its_own_queries_from_a_template():
    """
    ★ **Deprecate** MKS. The financial report views run **40 raw database
    queries between them** — `accounttrans.php` 17, `trialbal.php` 12,
    `incomestate.php` 9, `balanceshe.php` 2 — inside the template.

    One of them is dead on arrival:

        $this->db->where('Module', 'ST');
        $query = $this->db->get('supplier_invoice');
        $supplierLists = $query->result_array();     // assigned, never read

    `$supplierLists` is never used; the loop below it iterates `$supplierList`,
    the controller's variable. The query runs on every render and its result is
    thrown away.

    Here every figure comes from a service, and the serializers hold no queries.
    """
    from apps.reporting import serializers, views

    for module in (views, serializers):
        source = open(module.__file__, encoding="utf-8").read()
        assert "objects.raw(" not in source
        assert "cursor()" not in source


def test_parity_receivables_are_not_set_equal_to_revenue(chart, period, post, d, c):
    """
    ★ **Deprecate** MKS. `balanceshe.php` line 238:

        $accounts_receivable = $total_revenue;

    Receivable was set equal to revenue, so every invoice ever raised showed as
    outstanding and no payment ever reduced it.

    Here the receivable account carries its own balance, and collecting reduces
    it.
    """
    from apps.finance.services import ledger_service

    post(on=date(2026, 3, 1), lines=[d("1200", 1000), c("4000", 1000)])
    post(on=date(2026, 4, 1), lines=[d("1100", 600), c("1200", 600)])

    receivable = ledger_service.account_balance(chart["1200"], as_of=date(2026, 12, 31))
    income = ledger_service.income_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )

    assert income["total_income"] == Decimal("1000.0000")
    assert receivable["balance"] == Decimal("400.0000")
    assert receivable["balance"] != income["total_income"]


def test_parity_the_currency_is_not_hardcoded_to_usd(admin_client, chart, period):
    """
    ★ **Deprecate** MKS. `balanceshe.php` prints every figure as
    `USD <?= number_format($x, 2) ?>` — a hardcoded literal, in a system that
    carries a full multi-currency module.

    Here amounts are returned as unformatted strings and the currency is the
    school's, decided once in settings rather than typed into a template.
    """
    from apps.reporting import views

    source = open(views.__file__, encoding="utf-8").read()
    assert "USD" not in source

    body = admin_client.get(
        f"{BASE}/cash-flow/?date_from=2026-01-01&date_to=2026-12-31"
    ).json()
    assert body["movement"] == "0.0000"


def test_parity_undefined_variables_cannot_reach_a_report(admin_client, chart, period):
    """
    ★ **Deprecate** MKS. `balanceshe.php` reads `$prepaid_expenses` and
    `$short_term_investments` in four places. **Neither is assigned anywhere in
    the codebase** — they are undefined, so both balance-sheet lines can never
    render and both contribute zero to the total.

    A typed response cannot carry a field nothing produced.
    """
    body = admin_client.get(
        f"{BASE}/cash-flow/?date_from=2026-01-01&date_to=2026-12-31"
    ).json()

    for key in ("operating", "investing", "financing", "reconciles"):
        assert key in body
    assert body["operating"]["total"] == "0.0000"
