"""
Payroll and Fixed Assets, into the same ledger.

Both modules post to Finance, and both were places where the legacy system did
something worse than nothing: `Payroll::payslip()` read `net_salary` from the
request and stored whatever was POSTed, and depreciation was recomputed on every
report so an asset's book value changed depending on when you looked at it.

The seam under test is narrow and specific — a module computes a figure, Finance
records it, and the trial balance still balances. If any of the three is wrong
the school's accounts are wrong, and nothing in either module's own suite would
say so.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.finance.services import ledger_service

pytestmark = pytest.mark.django_db

ZERO = Decimal("0")


def assert_balances(trial_balance):
    assert trial_balance["total_debit"] == trial_balance["total_credit"], (
        f"trial balance out by "
        f"{trial_balance['total_debit'] - trial_balance['total_credit']}"
    )
    return trial_balance


# ------------------------------------------------------------------- payroll


@pytest.fixture
def salaried(school):
    """
    Basic 1,000, PAYE 20% of gross. Net 800.

    Deliberately simple: the arithmetic is not what is under test here, the
    join between three modules is.
    """
    from apps.payroll.models import (
        SalaryComponent,
        SalaryStructure,
        SalaryStructureLine,
    )

    paye = SalaryComponent.objects.create(
        code="PAYE",
        name="PAYE",
        kind="deduction",
        basis="percent_of_gross",
        is_statutory=True,
        sequence=90,
        account=school["chart"]["2200"],
    )
    structure = SalaryStructure.objects.create(
        staff=school["staff"],
        effective_from=date(2026, 1, 1),
        basic_salary=Decimal("1000"),
    )
    SalaryStructureLine.objects.create(
        structure=structure, component=paye, percent=Decimal("20")
    )
    return structure


def test_a_payslip_is_computed_by_the_server_not_taken_from_the_request(
    school, salaried
):
    """
    ★ BR-PAY-001, the module's headline defect.

    `Payroll::payslip()` read `net_salary` straight out of the request and
    stored it — so whatever the browser sent became the figure the school paid,
    and nothing on the server ever checked it. Here the number comes from the
    salary structure and nowhere else.
    """
    from apps.payroll.services import payroll_service

    run = payroll_service.create_run(
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        user=school["admin"],
    )
    payslip = payroll_service.generate_payslip(
        run=run, staff=school["staff"], user=school["admin"]
    )

    assert payslip.basic == Decimal("1000.0000")
    assert payslip.gross_earnings == Decimal("1000.0000")
    assert payslip.total_deductions == Decimal("200.0000")
    assert payslip.net_pay == Decimal("800.0000")


def test_approving_a_run_posts_it_and_the_ledger_still_balances(school, salaried):
    """
    Payroll → Finance.

    Legacy posted nothing at all, so a school's largest single cost never
    appeared in its accounts. The figure has to reach the ledger *and* leave it
    balanced.
    """
    from apps.payroll.services import payroll_service

    run = payroll_service.create_run(
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        user=school["admin"],
    )
    payroll_service.generate_run(run=run, user=school["admin"])
    payroll_service.approve_run(run=run, user=school["accountant"])

    assert_balances(ledger_service.trial_balance())

    statement = ledger_service.income_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 1, 31)
    )
    assert statement["total_expenses"] >= Decimal("1000.0000"), (
        "a payroll run was approved and the school's accounts show no cost"
    )


def test_an_unapproved_run_posts_nothing(school, salaried):
    """
    ★ The separation legacy had no notion of.

    A payslip existed the moment the form was submitted — there was no approval
    step anywhere in the module. Here HR prepares and Finance authorises, and
    nothing reaches the ledger in between.
    """
    from apps.payroll.services import payroll_service

    run = payroll_service.create_run(
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
        user=school["admin"],
    )
    payroll_service.generate_run(run=run, user=school["admin"])

    statement = ledger_service.income_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 1, 31)
    )
    assert statement["total_expenses"] == ZERO, (
        "an unapproved payroll run reached the ledger"
    )
    assert run.journal_entry_id is None


# -------------------------------------------------------------- fixed assets


@pytest.fixture
def asset(school):
    """Cost 12,000, residual 2,000, straight line at 20% a year."""
    from apps.fixedassets.models import AssetCategory, DepreciationMethod
    from apps.fixedassets.services import asset_service

    method = DepreciationMethod.objects.create(
        name="Straight line 20%", basis="straight_line", annual_rate=Decimal("20")
    )
    category = AssetCategory.objects.create(
        code="EQUIP",
        name="Equipment",
        default_method=method,
        asset_account=school["chart"]["1500"],
        accumulated_depreciation_account=school["chart"]["1300"],
        depreciation_expense_account=school["chart"]["5400"],
    )
    return asset_service.register_asset(
        name="Minibus",
        category=category,
        cost=Decimal("12000"),
        residual_value=Decimal("2000"),
        purchase_date=date(2026, 1, 1),
    )


def _depreciate(school, start, end):
    from apps.fixedassets.services import depreciation_service

    run = depreciation_service.create_run(
        period_start=start, period_end=end, user=school["accountant"]
    )
    return depreciation_service.post_run(run=run, user=school["accountant"])


def _depreciate_until_exhausted(school, *, years):
    """
    Run monthly depreciation until there is nothing left to charge.

    A fully depreciated asset produces an **empty run**, and posting an empty
    run raises — correctly. That refusal is the cap working, so it is the exit
    condition rather than an error to work around, and the month it happens in
    is returned so a caller can assert the asset stopped rather than ran out of
    calendar.
    """
    from apps.fixedassets.services.depreciation_service import FixedAssetError

    charged = 0
    for year in years:
        for month in range(1, 13):
            try:
                _depreciate(school, date(year, month, 1), date(year, month, 28))
            except FixedAssetError as exc:
                if "nothing to post" in str(exc):
                    return charged
                raise
            charged += 1
    raise AssertionError(
        f"the asset was still being depreciated after {charged} monthly runs; "
        f"the residual-value cap never took effect"
    )


def test_depreciation_is_stored_once_not_recomputed_on_every_report(school, asset):
    """
    ★ BR-FAS-002. Legacy recomputed depreciation inside the report, so an
    asset's book value depended on the day you ran the report rather than on
    what had actually been charged.
    """
    from apps.fixedassets.services import depreciation_service

    _depreciate(school, date(2026, 1, 1), date(2026, 1, 31))

    first = depreciation_service.net_book_value(asset)
    assert first < asset.cost

    # Reading it again changes nothing — the charge is a row, not a formula.
    assert depreciation_service.net_book_value(asset) == first
    assert_balances(ledger_service.trial_balance())


def test_an_impairment_reduces_book_value_and_the_ledger_agrees(school, asset):
    """
    Module 26 added impairment because the cash-flow statement double-counted
    depreciation without it. The register and the ledger have to move together
    or the balance sheet and the asset list disagree.
    """
    from apps.fixedassets.services import depreciation_service, impairment_service

    _depreciate(school, date(2026, 1, 1), date(2026, 1, 31))
    before = depreciation_service.net_book_value(asset)

    impairment_service.impair(
        asset=asset,
        recoverable_amount=before - Decimal("500"),
        reason="Accident damage",
        impairment_date=date(2026, 2, 1),
        user=school["accountant"],
    )

    asset.refresh_from_db()
    assert depreciation_service.net_book_value(asset) == before - Decimal("500")
    assert_balances(ledger_service.trial_balance())


def test_depreciation_never_takes_an_asset_below_its_residual_value(school, asset):
    """
    ★ The cap that makes a fixed asset register trustworthy over time.

    Without it an asset held long enough goes negative, and the balance sheet
    reports a liability where a minibus used to be. Six years of monthly runs at
    20% a year is well past the point where an uncapped charge would.
    """
    from apps.fixedassets.services import depreciation_service

    charged = _depreciate_until_exhausted(school, years=range(2026, 2032))

    asset.refresh_from_db()
    book_value = depreciation_service.net_book_value(asset)
    assert book_value == asset.residual_value, (
        f"after {charged} monthly charges the asset stands at {book_value}, "
        f"not its residual value of {asset.residual_value}"
    )
    # The identity that matters: everything depreciable was charged, and not a
    # cent more. The *number of runs* is not asserted — these periods are
    # 1st-to-28th, so they leave gaps and the count is a property of the test's
    # calendar rather than of the module.
    assert depreciation_service.accumulated_depreciation(asset) == (
        asset.cost - asset.residual_value
    )
    assert_balances(ledger_service.trial_balance())


def test_an_impaired_asset_is_not_depreciated_back_below_its_residual(
    school, asset
):
    """
    Impairment and depreciation both reduce the same figure, from two modules'
    worth of code. The cap has to account for both, or the two together walk the
    asset below its floor even though neither does so alone.
    """
    from apps.fixedassets.services import depreciation_service, impairment_service

    impairment_service.impair(
        asset=asset,
        recoverable_amount=Decimal("2500"),
        reason="Written down after a survey",
        impairment_date=date(2026, 1, 2),
        user=school["accountant"],
    )

    _depreciate_until_exhausted(school, years=range(2026, 2032))

    asset.refresh_from_db()
    book_value = depreciation_service.net_book_value(asset)
    assert book_value == asset.residual_value, (
        f"impairment and depreciation together walked the asset to {book_value}, "
        f"past its residual value of {asset.residual_value}"
    )
    assert_balances(ledger_service.trial_balance())
