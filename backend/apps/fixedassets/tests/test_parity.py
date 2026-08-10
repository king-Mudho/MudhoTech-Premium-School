"""
Functional parity — Fixed Assets.

The Blueprint recorded depreciation as data-driven and decided to **Preserve**
it, marking the calculation site UNKNOWN-2. This module located the site and
overrode that decision — see the module docstring in
`apps/fixedassets/models.py`. These tests encode the corrected decisions.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.fixedassets.models import (
    Asset,
    AssetDisposal,
    DepreciationCharge,
    DepreciationRun,
)
from apps.fixedassets.services import asset_service, depreciation_service

pytestmark = pytest.mark.django_db

FULL_YEAR = {"period_start": date(2026, 1, 1), "period_end": date(2026, 12, 31)}


# ----------------------------------------------------------------- the types


def test_parity_asset_money_is_decimal_not_varchar():
    """
    **Deprecate** MKS (BR-FIN-002). `assets.purchase_price`, `.insured_value`,
    `.scrap_value`, `.replacement_cost` and `.base_cost` are all `varchar`, as
    are every column of `book_depreciation` including `nbv`.
    """
    for field_name in ("cost", "residual_value"):
        field = Asset._meta.get_field(field_name)
        assert field.get_internal_type() == "DecimalField"
        assert (field.max_digits, field.decimal_places) == (18, 4)

    for field_name in ("opening_accumulated", "amount", "closing_accumulated"):
        field = DepreciationCharge._meta.get_field(field_name)
        assert (field.max_digits, field.decimal_places) == (18, 4)


def test_parity_asset_dates_are_real_dates():
    """
    **Deprecate** MKS. `assets.purchase_date varchar(60)`,
    `replacement_date varchar(60)`, `date_captured varchar(60)`.
    """
    for field_name in ("purchase_date", "in_service_date"):
        assert Asset._meta.get_field(field_name).get_internal_type() == "DateField"


def test_parity_asset_relationships_are_foreign_keys(asset):
    """
    **Deprecate** MKS. `assets.asset_type`, `.master_asset`, `.department`,
    `.employee` and `.supplier` were all `varchar` name strings, and
    `assettypes.accum_dep` / `.dep_expenses` were GL account **names**.
    """
    assert Asset._meta.get_field("category").many_to_one
    assert Asset._meta.get_field("parent").many_to_one
    assert Asset._meta.get_field("department").many_to_one
    assert Asset._meta.get_field("custodian").many_to_one


# ------------------------------------------------- the Blueprint correction


def test_parity_the_depreciation_basis_actually_changes_the_answer(
    asset, straight_line, reducing_balance, units_method
):
    """
    ★ **Blueprint correction, BR-FIN-006: Preserve → Deprecate.**

    The Blueprint praised legacy's depreciation as a data-driven design worth
    preserving. It is not one. `Book_depreciation::calculate()` writes `dpmethod`
    onto the row and then never reads `depreciation_basis`, `percentage`,
    `no_of_years`, `total_units` or `initial_percentage` — so all three bases
    produced an identical number and the "data-driven" table had no effect.
    """
    results = {}
    for method, units in [
        (straight_line, None),
        (reducing_balance, None),
        (units_method, Decimal("10000")),
    ]:
        asset.method = method
        asset.save()
        results[method.basis] = depreciation_service.charge_for(
            asset, units_used=units, **FULL_YEAR
        )["amount"]

    assert len(set(results.values())) == 3, (
        f"each basis must give its own answer, got {results}"
    )
    assert results["straight_line"] == Decimal("1800.0000")
    assert results["reducing_balance"] == Decimal("2500.0000")
    assert results["units_of_production"] == Decimal("900.0000")


def test_parity_the_charge_does_not_depend_on_when_it_is_calculated(asset):
    """
    ★ **Deprecate** MKS. Legacy's denominator was `$days` — the time **elapsed
    since purchase** — so `(cost − residual) / days` shrank the longer you left
    it, and running the screen later made the asset depreciate more slowly.

    Here the same period always yields the same charge.
    """
    first = depreciation_service.charge_for(asset, **FULL_YEAR)["amount"]
    second = depreciation_service.charge_for(asset, **FULL_YEAR)["amount"]
    assert first == second == Decimal("1800.0000")


def test_parity_an_asset_stops_at_its_residual_value(asset):
    """
    **Improve** on MKS, which had no cap: `$nbv = $purchasevalue − (...)` ignored
    the residual value entirely and could go negative.
    """
    total = Decimal("0")
    opening = Decimal("0")
    for _ in range(20):  # far more years than the five-year life
        charge = depreciation_service.charge_for(
            asset, opening_accumulated=opening, **FULL_YEAR
        )["amount"]
        total += charge
        opening += charge
    assert total == asset.depreciable_amount == Decimal("9000.0000")
    assert asset.cost - opening == asset.residual_value


def test_parity_the_initial_allowance_is_actually_applied(category):
    """
    **Deprecate** MKS, which stored `initial_percentage` in the methods table and
    then hardcoded `$initial_allowance = 0` in the calculation.
    """
    from apps.fixedassets.models import DepreciationMethod

    method = DepreciationMethod.objects.create(
        name="With allowance",
        basis="straight_line",
        annual_rate=Decimal("20"),
        initial_allowance_percent=Decimal("10"),
    )
    asset = asset_service.register_asset(
        name="Kit", category=category, cost=Decimal("10000"),
        residual_value=Decimal("1000"), purchase_date=date(2026, 1, 1), method=method,
    )
    assert depreciation_service.charge_for(asset, **FULL_YEAR)["amount"] == Decimal(
        "2800.0000"
    )


def test_parity_a_zero_length_period_does_not_divide_by_zero(category):
    """
    **Improve** on MKS. When `startdate` equalled `purchasedate`, legacy's
    `$days` was 0 and `($purchasevalue − $residual) / $days` raised a division by
    zero.
    """
    asset = asset_service.register_asset(
        name="Same day", category=category, cost=Decimal("1000"),
        purchase_date=date(2026, 6, 1),
    )
    result = depreciation_service.charge_for(
        asset, period_start=date(2026, 6, 1), period_end=date(2026, 6, 1)
    )
    assert result["amount"] >= Decimal("0")


# ------------------------------------------------------ runs supersede state


def test_parity_a_run_supersedes_rather_than_accumulating_answers(
    asset, chart, period
):
    """
    **Deprecate** MKS. Every press of `calculate` inserted a fresh
    `book_depreciation` row and superseded nothing, so the table filled with
    contradictory answers for the same asset and nothing said which was current.

    Here a period can be run once, and accumulated depreciation is the sum of
    posted charges.
    """
    from apps.fixedassets.services.depreciation_service import FixedAssetError

    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.create_run(**FULL_YEAR)
    assert exc.value.code == "run_exists"

    assert DepreciationCharge.objects.filter(asset=asset).count() == 1
    assert depreciation_service.accumulated_depreciation(asset) == Decimal("1800.0000")


def test_parity_a_draft_run_does_not_move_net_book_value(asset):
    """A calculation that has not been approved must not change the accounts."""
    depreciation_service.create_run(**FULL_YEAR)
    assert depreciation_service.accumulated_depreciation(asset) == Decimal("0")


# ------------------------------------------------------------ ledger linkage


def test_parity_depreciation_posts_to_the_ledger(asset, chart, period):
    """
    ★ **Improve** on MKS. `assettypes` carried `accum_dep` and `dep_expenses` as
    GL account name strings, but nothing ever posted — the link existed only as
    intent. Dr Depreciation Expense, Cr Accumulated Depreciation.
    """
    from apps.finance.services import ledger_service

    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    assert run.journal_entry is not None and run.journal_entry.is_balanced
    assert ledger_service.account_balance(chart["5400"])["balance"] == Decimal("1800.0000")
    assert ledger_service.account_balance(chart["1300"])["balance"] == Decimal("-1800.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_parity_an_asset_is_capitalised_before_it_is_depreciated(asset, chart):
    """
    A gap this build found and closed: depreciation credits accumulated
    depreciation and disposal credits the asset account, so the cost has to be
    debited there first. Without the opening entry an asset account could only
    ever go negative.
    """
    assert asset.acquisition_entry is not None
    assert asset.acquisition_entry.lines.get(account=chart["1500"]).debit == Decimal(
        "10000.0000"
    )


def test_parity_disposal_exists_at_all(asset, chart, period):
    """
    **Deprecate** MKS. There was no disposal — `Asset::delete($id)` hard-deleted
    the row, taking the purchase cost and history with it.
    """
    from apps.fixedassets.models import DisposalKind

    disposal = asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.SALE,
        disposal_date=date(2026, 12, 31), proceeds=Decimal("9500"),
    )
    assert AssetDisposal.objects.count() == 1
    assert Asset.all_objects.filter(pk=asset.pk).exists()
    assert disposal.gain_or_loss == Decimal("-500.0000")


# -------------------------------------------------------------- permissions


def test_parity_fixed_assets_have_their_own_permissions(seeded):
    """
    **Deprecate** MKS. `Asset`, `Assettypes`, `Accummdeprec`,
    `Book_depreciation`, `Depreciationexpenses` and `Depreciationmethods` all
    gated on `hasPrivilege('class', …)` — the Academics class permission — and
    `Asset::edit()` had **no gate at all**.
    """
    from apps.accounts.models import PermissionModule, Role

    for code in (
        "fixedassets.asset",
        "fixedassets.category",
        "fixedassets.depreciation",
        "fixedassets.disposal",
        "fixedassets.report",
    ):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    teacher = Role.objects.get(code="teacher")
    assert not teacher.permissions.filter(
        module__code__startswith="fixedassets."
    ).exists()

    accountant = Role.objects.get(code="accountant")
    assert accountant.permissions.filter(
        module__code="fixedassets.depreciation", can_approve=True
    ).exists(), "posting a run is an approve action"


# ----------------------------------------------------- not carried forward


def test_parity_the_five_unused_assettype_account_columns_are_not_carried_over():
    """
    Legacy's `assettypes` had six account-name columns — `accum_dep`,
    `dep_expenses`, `revaluation`, `insurance`, `tax_dep`, `book_dep`. Only the
    first two are ever referenced anywhere in the codebase; the other four are
    dead. Carrying them forward would preserve four fields nothing fills in.
    """
    from apps.fixedassets.models import AssetCategory

    field_names = {f.name for f in AssetCategory._meta.get_fields()}
    for dead in ("revaluation", "insurance", "tax_dep", "book_dep"):
        assert dead not in field_names
    assert "accumulated_depreciation_account" in field_names
    assert "depreciation_expense_account" in field_names


def test_parity_computed_columns_are_not_stored_on_the_asset():
    """
    **Deprecate** MKS. `book_depreciation` stored `total`, `prioryears`,
    `currentyear`, `currentperiod` and `nbv` as `varchar(100)` — all derived, all
    recomputed from scratch each time, and `prioryears` simply copied from
    `currentyear`.
    """
    field_names = {f.name for f in Asset._meta.get_fields()}
    for derived in ("nbv", "prioryears", "currentyear", "currentperiod"):
        assert derived not in field_names
