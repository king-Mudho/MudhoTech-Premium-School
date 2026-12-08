"""
Depreciation calculations.

Legacy's `Book_depreciation::calculate()` produced the same number regardless of
method, from arithmetic that divided a per-day rate by thirty to get a "month".
These tests assert what each basis should actually produce.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.fields import ZERO
from apps.fixedassets.models import (
    Asset,
    AssetStatus,
    DepreciationCharge,
    DepreciationRun,
    DepreciationRunStatus,
)
from apps.fixedassets.services import asset_service, depreciation_service
from apps.fixedassets.services.depreciation_service import FixedAssetError

pytestmark = pytest.mark.django_db

FULL_YEAR = {"period_start": date(2026, 1, 1), "period_end": date(2026, 12, 31)}


# ------------------------------------------------------------- straight line


def test_straight_line_by_rate(asset):
    """
    Cost 10,000 less residual 1,000 = 9,000 depreciable, at 20% a year = 1,800.
    365 days of a 365-day year, so the full annual charge.
    """
    result = depreciation_service.charge_for(asset, **FULL_YEAR)
    assert result["amount"] == Decimal("1800.0000")


def test_straight_line_by_useful_life_matches_the_equivalent_rate(
    asset, five_year_life
):
    """A five-year life and 20% a year are the same policy, so the same charge."""
    asset.method = five_year_life
    asset.save()
    assert depreciation_service.charge_for(asset, **FULL_YEAR)["amount"] == Decimal(
        "1800.0000"
    )


def test_straight_line_is_flat_year_on_year(asset):
    """The defining property: the same charge every year."""
    first = depreciation_service.charge_for(asset, **FULL_YEAR)["amount"]
    second = depreciation_service.charge_for(
        asset,
        period_start=date(2027, 1, 1),
        period_end=date(2027, 12, 31),
        opening_accumulated=first,
    )["amount"]
    assert first == second == Decimal("1800.0000")


def test_a_partial_period_is_pro_rated_by_days(asset):
    """
    BR-FAS-004. 31 days of a 365-day year at 1,800 a year.

    Legacy's equivalent divided the depreciable amount by the days *elapsed
    since purchase*, so the charge depended on when the screen was opened.
    """
    result = depreciation_service.charge_for(
        asset, period_start=date(2026, 1, 1), period_end=date(2026, 1, 31)
    )
    assert result["amount"] == Decimal("152.8767")  # 1800 * 31/365


def test_depreciation_starts_on_the_in_service_date_not_the_purchase_date(category):
    """
    BR-FAS-003. Bought in December, commissioned in February — December and
    January are not charged.
    """
    from apps.finance.models import FiscalPeriod

    # Capitalisation is dated to the purchase, so 2025 needs a period too.
    FiscalPeriod.objects.create(
        name="2025", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31)
    )
    asset = asset_service.register_asset(
        name="Photocopier",
        category=category,
        cost=Decimal("10000"),
        residual_value=Decimal("1000"),
        purchase_date=date(2025, 12, 1),
        in_service_date=date(2026, 2, 1),
    )
    result = depreciation_service.charge_for(
        asset, period_start=date(2026, 1, 1), period_end=date(2026, 2, 28)
    )
    # 28 days in service (1–28 February), not 59.
    assert result["amount"] == Decimal("138.0822")  # 1800 * 28/365


# --------------------------------------------------------- reducing balance


def test_reducing_balance_charges_a_share_of_net_book_value(asset, reducing_balance):
    """25% of 10,000 = 2,500 — on cost, because nothing has been charged yet."""
    asset.method = reducing_balance
    asset.save()
    assert depreciation_service.charge_for(asset, **FULL_YEAR)["amount"] == Decimal(
        "2500.0000"
    )


def test_reducing_balance_falls_each_year(asset, reducing_balance):
    """
    The defining property, and the one legacy could not produce because it never
    read the basis: year two charges 25% of 7,500, not of 10,000.
    """
    asset.method = reducing_balance
    asset.save()
    first = depreciation_service.charge_for(asset, **FULL_YEAR)["amount"]
    second = depreciation_service.charge_for(
        asset,
        period_start=date(2027, 1, 1),
        period_end=date(2027, 12, 31),
        opening_accumulated=first,
    )["amount"]
    assert first == Decimal("2500.0000")
    assert second == Decimal("1875.0000")
    assert second < first


def test_the_three_bases_produce_different_numbers(
    asset, straight_line, reducing_balance, units_method
):
    """
    ★ The heart of the finding. In legacy all three produced the same figure,
    because `depreciation_basis` was stored and never read.
    """
    charges = set()
    for method, units in [
        (straight_line, None),
        (reducing_balance, None),
        (units_method, Decimal("10000")),
    ]:
        asset.method = method
        asset.save()
        charges.add(
            depreciation_service.charge_for(asset, units_used=units, **FULL_YEAR)["amount"]
        )
    assert len(charges) == 3, f"all three bases produced {charges}"


# ------------------------------------------------------- units of production


def test_units_of_production_charges_by_output(asset, units_method):
    """10,000 units of an expected 100,000 = a tenth of 9,000 = 900."""
    asset.method = units_method
    asset.save()
    result = depreciation_service.charge_for(
        asset, units_used=Decimal("10000"), **FULL_YEAR
    )
    assert result["amount"] == Decimal("900.0000")


def test_units_of_production_is_not_pro_rated_by_days(asset, units_method):
    """Wear, not time — a short period with the same output charges the same."""
    asset.method = units_method
    asset.save()
    full = depreciation_service.charge_for(asset, units_used=Decimal("10000"), **FULL_YEAR)
    month = depreciation_service.charge_for(
        asset,
        units_used=Decimal("10000"),
        period_start=date(2026, 1, 1),
        period_end=date(2026, 1, 31),
    )
    assert full["amount"] == month["amount"]


def test_units_of_production_without_units_is_an_error(asset, units_method):
    asset.method = units_method
    asset.save()
    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.charge_for(asset, **FULL_YEAR)
    assert exc.value.code == "units_required"


# ---------------------------------------------------------------- the cap


def test_an_asset_never_depreciates_below_its_residual_value(asset):
    """
    ★ BR-FAS-002. Legacy had no cap at all, so an asset depreciated past its
    scrap value indefinitely and net book value went negative.
    """
    result = depreciation_service.charge_for(
        asset, opening_accumulated=Decimal("8500"), **FULL_YEAR
    )
    # Only 500 of the 9,000 depreciable amount is left, not the usual 1,800.
    assert result["amount"] == Decimal("500.0000")


def test_a_fully_depreciated_asset_charges_nothing(asset):
    result = depreciation_service.charge_for(
        asset, opening_accumulated=Decimal("9000"), **FULL_YEAR
    )
    assert result["amount"] == Decimal("0")
    assert result["reason"] == "fully_depreciated"


def test_an_asset_with_no_residual_depreciates_to_zero(category):
    asset = asset_service.register_asset(
        name="Laptop",
        category=category,
        cost=Decimal("1000"),
        purchase_date=date(2026, 1, 1),
    )
    result = depreciation_service.charge_for(
        asset, opening_accumulated=Decimal("900"), **FULL_YEAR
    )
    assert result["amount"] == Decimal("100.0000")


# ---------------------------------------------------------------- exclusions


def test_an_asset_with_no_method_charges_nothing(category, straight_line):
    category.default_method = None
    category.save()
    asset = asset_service.register_asset(
        name="Land", category=category, cost=Decimal("50000"),
        purchase_date=date(2026, 1, 1),
    )
    result = depreciation_service.charge_for(asset, **FULL_YEAR)
    assert result["amount"] == Decimal("0") and result["reason"] == "no_method"


def test_a_disposed_asset_charges_nothing(asset):
    """BR-FAS-005."""
    asset.status = AssetStatus.DISPOSED
    asset.save()
    result = depreciation_service.charge_for(asset, **FULL_YEAR)
    assert result["amount"] == Decimal("0") and result["reason"] == "not_in_use"


def test_an_asset_not_yet_in_service_charges_nothing(category):
    asset = asset_service.register_asset(
        name="Future kit",
        category=category,
        cost=Decimal("5000"),
        purchase_date=date(2026, 1, 1),
        in_service_date=date(2027, 1, 1),
    )
    result = depreciation_service.charge_for(asset, **FULL_YEAR)
    assert result["amount"] == Decimal("0") and result["reason"] == "not_yet_in_service"


def test_an_initial_allowance_is_charged_once_in_the_first_period(
    category, db
):
    """
    Legacy stored `initial_percentage` and hardcoded `$initial_allowance = 0`,
    so it never had any effect.
    """
    from apps.fixedassets.models import DepreciationMethod

    method = DepreciationMethod.objects.create(
        name="SL 20% with 10% initial allowance",
        basis="straight_line",
        annual_rate=Decimal("20"),
        initial_allowance_percent=Decimal("10"),
    )
    asset = asset_service.register_asset(
        name="Generator",
        category=category,
        cost=Decimal("10000"),
        residual_value=Decimal("1000"),
        purchase_date=date(2026, 1, 1),
        method=method,
    )
    first = depreciation_service.charge_for(asset, **FULL_YEAR)["amount"]
    second = depreciation_service.charge_for(
        asset,
        period_start=date(2027, 1, 1),
        period_end=date(2027, 12, 31),
        opening_accumulated=first,
    )["amount"]
    assert first == Decimal("2800.0000")  # 1800 + 10% of 10,000
    assert second == Decimal("1800.0000")  # not repeated


# --------------------------------------------------------------------- runs


def test_a_run_covers_the_whole_register(category, asset, db):
    asset_service.register_asset(
        name="Second asset",
        category=category,
        cost=Decimal("4000"),
        purchase_date=date(2026, 1, 1),
    )
    run = depreciation_service.create_run(**FULL_YEAR)
    assert run.charges.count() == 2
    assert run.status == DepreciationRunStatus.DRAFT


def test_two_runs_cannot_cover_the_same_period(asset):
    depreciation_service.create_run(**FULL_YEAR)
    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.create_run(**FULL_YEAR)
    assert exc.value.code == "run_exists"


def test_a_posted_run_blocks_an_overlapping_period(asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)
    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.create_run(
            period_start=date(2026, 6, 1), period_end=date(2027, 5, 31)
        )
    assert exc.value.code == "period_overlaps"


def test_accumulated_depreciation_only_counts_posted_runs(asset, chart, period):
    """BR-FAS-006 — a draft run must not move net book value."""
    run = depreciation_service.create_run(**FULL_YEAR)
    assert depreciation_service.accumulated_depreciation(asset) == Decimal("0")

    depreciation_service.post_run(run=run)
    assert depreciation_service.accumulated_depreciation(asset) == Decimal("1800.0000")


def test_a_second_run_opens_where_the_first_closed(asset, chart, period):
    from apps.finance.models import FiscalPeriod

    FiscalPeriod.objects.create(
        name="2027", start_date=date(2027, 1, 1), end_date=date(2027, 12, 31)
    )
    first = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=first)

    second = depreciation_service.create_run(
        period_start=date(2027, 1, 1), period_end=date(2027, 12, 31)
    )
    charge = second.charges.get(asset=asset)
    assert charge.opening_accumulated == Decimal("1800.0000")
    assert charge.closing_accumulated == Decimal("3600.0000")


def test_a_draft_run_can_be_discarded(asset):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.delete_run(run=run)
    assert not DepreciationRun.objects.exists()
    assert not DepreciationCharge.objects.exists()


def test_a_posted_run_cannot_be_discarded(asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)
    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.delete_run(run=run)
    assert exc.value.code == "run_is_posted"


def test_preview_explains_why_an_asset_charges_nothing(category, db):
    """An operator needs to know why something is not depreciating."""
    asset_service.register_asset(
        name="Not yet in service",
        category=category,
        cost=Decimal("5000"),
        purchase_date=date(2026, 1, 1),
        in_service_date=date(2028, 1, 1),
    )
    preview = depreciation_service.preview_run(**FULL_YEAR)
    assert preview["rows"][0]["reason"] == "not_yet_in_service"
    assert preview["total"] == Decimal("0")


# ------------------------------------------------------------------ the audit


def _impair(asset, recoverable, on=date(2026, 2, 1)):
    from apps.fixedassets.services import impairment_service

    return impairment_service.impair(
        asset=asset, recoverable_amount=Decimal(recoverable), reason="Damaged",
        impairment_date=on,
    )


def test_disposing_of_an_impaired_asset_counts_the_impairment(asset, chart):
    """
    BR-FAS-018. An asset written down to 6,000 and sold for 6,000 has no further
    loss: the 4,000 was recognised when it was impaired. Both charges sit in
    accumulated depreciation, and both come out of it on disposal.
    """
    from apps.finance.services import ledger_service

    _impair(asset, "6000")
    disposal = asset_service.dispose_asset(
        asset=asset, kind="sale", disposal_date=date(2026, 3, 1),
        proceeds=Decimal("6000"),
    )
    assert disposal.net_book_value == Decimal("6000.0000")
    assert disposal.gain_or_loss == ZERO
    assert ledger_service.account_balance(chart["1300"])["balance"] == ZERO


def test_the_register_shows_the_impaired_book_value(asset):
    """BR-FAS-018."""
    _impair(asset, "6000")
    row = asset_service.register_report()["rows"][0]
    assert row["net_book_value"] == Decimal("6000.0000")


def test_reducing_balance_runs_on_the_impaired_value(category, reducing_balance, period):
    """BR-FAS-018. 25% a year of the 4,000 left after the write-down, not of 10,000."""
    reducing = asset_service.register_asset(
        name="Lathe", category=category, cost=Decimal("10000"),
        purchase_date=date(2026, 1, 1), method=reducing_balance,
    )
    _impair(reducing, "4000", on=date(2026, 1, 2))
    result = depreciation_service.charge_for(
        reducing, period_start=date(2026, 1, 1), period_end=date(2026, 12, 31)
    )
    assert result["amount"] == Decimal("1000.0000")


def test_a_run_is_posted_once(asset):
    """BR-FAS-019. A second post from an older copy is refused."""
    run = depreciation_service.create_run(
        period_start=date(2026, 1, 1), period_end=date(2026, 3, 31)
    )
    first = DepreciationRun.objects.get(pk=run.pk)
    second = DepreciationRun.objects.get(pk=run.pk)
    depreciation_service.post_run(run=first)

    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.post_run(run=second)
    assert exc.value.code == "already_posted"


def test_an_overlapping_draft_cannot_be_posted(asset):
    """BR-FAS-019. Two drafts over the same days: once one posts, the other cannot."""
    quarter = depreciation_service.create_run(
        period_start=date(2026, 1, 1), period_end=date(2026, 3, 31)
    )
    half = depreciation_service.create_run(
        period_start=date(2026, 1, 1), period_end=date(2026, 6, 30)
    )
    depreciation_service.post_run(run=quarter)
    charged = depreciation_service.accumulated_depreciation(asset)

    with pytest.raises(FixedAssetError) as exc:
        depreciation_service.post_run(run=half)
    assert exc.value.code == "period_overlaps"
    assert depreciation_service.accumulated_depreciation(asset) == charged


def test_an_asset_is_disposed_of_once(asset):
    """BR-FAS-019. A second disposal from an older copy is refused, not a 500."""
    first = Asset.objects.get(pk=asset.pk)
    second = Asset.objects.get(pk=asset.pk)
    asset_service.dispose_asset(asset=first, kind="scrap", disposal_date=date(2026, 3, 1))

    with pytest.raises(FixedAssetError) as exc:
        asset_service.dispose_asset(
            asset=second, kind="scrap", disposal_date=date(2026, 3, 1)
        )
    assert exc.value.code == "already_disposed"


def test_a_disposal_is_not_dated_inside_posted_depreciation(asset):
    """BR-FAS-020. Depreciation already posted to 30 June cannot be undone by a February disposal."""
    run = depreciation_service.create_run(
        period_start=date(2026, 1, 1), period_end=date(2026, 6, 30)
    )
    depreciation_service.post_run(run=run)

    with pytest.raises(FixedAssetError) as exc:
        asset_service.dispose_asset(asset=asset, kind="scrap", disposal_date=date(2026, 2, 1))
    assert exc.value.code == "disposal_before_posted_depreciation"
