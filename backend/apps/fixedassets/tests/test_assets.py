"""The register: adding, transferring and disposing of assets."""

from datetime import date
from decimal import Decimal

import pytest

from apps.fixedassets.models import Asset, AssetStatus, DisposalKind
from apps.fixedassets.services import asset_service, depreciation_service
from apps.fixedassets.services.depreciation_service import FixedAssetError

pytestmark = pytest.mark.django_db

FULL_YEAR = {"period_start": date(2026, 1, 1), "period_end": date(2026, 12, 31)}


# ------------------------------------------------------------------ register


def test_an_asset_code_is_allocated_from_a_sequence(category):
    """Legacy's `asset_code` was free text with no uniqueness constraint."""
    first = asset_service.register_asset(
        name="Desk", category=category, cost=Decimal("500"),
        purchase_date=date(2026, 1, 1),
    )
    second = asset_service.register_asset(
        name="Chair", category=category, cost=Decimal("200"),
        purchase_date=date(2026, 1, 1),
    )
    assert first.code != second.code
    assert first.code.startswith("FA")


def test_a_residual_above_cost_is_refused(category):
    with pytest.raises(FixedAssetError) as exc:
        asset_service.register_asset(
            name="Odd", category=category, cost=Decimal("100"),
            residual_value=Decimal("200"), purchase_date=date(2026, 1, 1),
        )
    assert exc.value.code == "residual_above_cost"


def test_a_zero_cost_asset_is_refused(category):
    with pytest.raises(FixedAssetError) as exc:
        asset_service.register_asset(
            name="Free", category=category, cost=Decimal("0"),
            purchase_date=date(2026, 1, 1),
        )
    assert exc.value.code == "cost_not_positive"


def test_an_asset_cannot_enter_service_before_purchase(category):
    with pytest.raises(FixedAssetError) as exc:
        asset_service.register_asset(
            name="Time traveller", category=category, cost=Decimal("100"),
            purchase_date=date(2026, 6, 1), in_service_date=date(2026, 1, 1),
        )
    assert exc.value.code == "in_service_before_purchase"


def test_an_asset_is_soft_deleted_not_destroyed(asset):
    """
    Legacy's `Asset::delete($id)` was a hard delete, taking the purchase cost and
    all history with it.
    """
    asset.delete()
    assert not Asset.objects.filter(pk=asset.pk).exists()
    assert Asset.all_objects.filter(pk=asset.pk).exists()


def test_transfer_moves_custody(asset, db):
    from apps.staff.models import Department

    department = Department.objects.create(name="TRANSPORT")
    asset_service.transfer_asset(asset=asset, department=department, location="Garage")
    asset.refresh_from_db()
    assert asset.department_id == department.pk and asset.location == "Garage"


# ------------------------------------------------------------------ disposal


def test_selling_above_book_value_is_a_gain(asset, chart, period):
    """Cost 10,000, one year's depreciation 1,800, NBV 8,200. Sold for 9,000."""
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    disposal = asset_service.dispose_asset(
        asset=asset,
        kind=DisposalKind.SALE,
        disposal_date=date(2026, 12, 31),
        proceeds=Decimal("9000"),
    )
    assert disposal.accumulated_at_disposal == Decimal("1800.0000")
    assert disposal.net_book_value == Decimal("8200.0000")
    assert disposal.gain_or_loss == Decimal("800.0000")


def test_selling_below_book_value_is_a_loss(asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    disposal = asset_service.dispose_asset(
        asset=asset,
        kind=DisposalKind.SALE,
        disposal_date=date(2026, 12, 31),
        proceeds=Decimal("5000"),
    )
    assert disposal.gain_or_loss == Decimal("-3200.0000")


def test_a_disposal_posts_a_balanced_entry(asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    disposal = asset_service.dispose_asset(
        asset=asset,
        kind=DisposalKind.SALE,
        disposal_date=date(2026, 12, 31),
        proceeds=Decimal("9000"),
    )
    entry = disposal.journal_entry
    assert entry is not None and entry.is_balanced
    # The asset leaves the books at its full original cost.
    assert entry.lines.get(account=chart["1500"]).credit == Decimal("10000.0000")


def test_a_disposal_removes_the_asset_from_the_ledger_entirely(asset, chart, period):
    """
    Cost out, accumulated depreciation out. Legacy's hard delete would have left
    the ledger permanently overstated — had anything ever posted to it.
    """
    from apps.finance.services import ledger_service

    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)
    asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.SALE,
        disposal_date=date(2026, 12, 31), proceeds=Decimal("9000"),
    )

    assert ledger_service.account_balance(chart["1500"])["balance"] == Decimal("0.0000")
    assert ledger_service.account_balance(chart["1300"])["balance"] == Decimal("0.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_a_disposed_asset_stops_depreciating(asset, chart, period):
    """BR-FAS-013."""
    asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.SCRAP, disposal_date=date(2026, 6, 30)
    )
    asset.refresh_from_db()
    assert asset.status == AssetStatus.DISPOSED
    assert depreciation_service.charge_for(asset, **FULL_YEAR)["amount"] == Decimal("0")


def test_an_asset_cannot_be_disposed_of_twice(asset, chart, period):
    asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.SCRAP, disposal_date=date(2026, 6, 30)
    )
    asset.refresh_from_db()
    with pytest.raises(FixedAssetError) as exc:
        asset_service.dispose_asset(
            asset=asset, kind=DisposalKind.SCRAP, disposal_date=date(2026, 7, 30)
        )
    assert exc.value.code == "already_disposed"


def test_a_scrap_cannot_have_proceeds(asset, chart, period):
    with pytest.raises(FixedAssetError) as exc:
        asset_service.dispose_asset(
            asset=asset, kind=DisposalKind.SCRAP,
            disposal_date=date(2026, 6, 30), proceeds=Decimal("100"),
        )
    assert exc.value.code == "proceeds_without_sale"


def test_disposal_before_purchase_is_refused(asset, chart, period):
    with pytest.raises(FixedAssetError) as exc:
        asset_service.dispose_asset(
            asset=asset, kind=DisposalKind.SCRAP, disposal_date=date(2025, 1, 1)
        )
    assert exc.value.code == "disposal_before_purchase"


def test_a_write_off_of_an_undepreciated_asset_is_a_full_loss(asset, chart, period):
    disposal = asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.WRITE_OFF, disposal_date=date(2026, 6, 30)
    )
    asset.refresh_from_db()
    assert asset.status == AssetStatus.WRITTEN_OFF
    assert disposal.gain_or_loss == Decimal("-10000.0000")
    assert disposal.journal_entry.is_balanced


def test_an_unwired_category_gives_a_register_with_no_ledger_presence(
    unwired_category, chart, period
):
    """
    The category's account wiring is the switch for GL integration, and it has to
    govern the whole lifecycle consistently. An unwired asset is never
    capitalised, so disposing of it must not credit an asset account that never
    received the cost — that would drive the account negative, which is exactly
    the bug this design avoids.
    """
    from apps.finance.services import ledger_service

    asset = asset_service.register_asset(
        name="Unwired", category=unwired_category, cost=Decimal("500"),
        purchase_date=date(2026, 1, 1),
    )
    assert asset.acquisition_entry_id is None

    disposal = asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.SCRAP, disposal_date=date(2026, 6, 30)
    )
    assert disposal.journal_entry_id is None
    assert disposal.gain_or_loss == Decimal("-500.0000"), "still a real book loss"
    assert ledger_service.trial_balance()["balanced"]


def test_a_wired_asset_is_capitalised_on_acquisition(asset, chart):
    """Dr the asset account, Cr accounts payable — the opening debit."""
    entry = asset.acquisition_entry
    assert entry is not None and entry.is_balanced
    assert entry.lines.get(account=chart["1500"]).debit == Decimal("10000.0000")
    assert entry.lines.get(account=chart["2000"]).credit == Decimal("10000.0000")


# -------------------------------------------------------------------- report


def test_the_register_report_shows_net_book_value(asset, chart, period):
    run = depreciation_service.create_run(**FULL_YEAR)
    depreciation_service.post_run(run=run)

    report = asset_service.register_report()
    row = report["rows"][0]
    assert row["cost"] == Decimal("10000.0000")
    assert row["accumulated_depreciation"] == Decimal("1800.0000")
    assert row["net_book_value"] == Decimal("8200.0000")
    assert report["total_net_book_value"] == Decimal("8200.0000")


def test_the_register_report_can_be_filtered_by_status(asset, category, chart, period):
    asset_service.register_asset(
        name="Still here", category=category, cost=Decimal("1000"),
        purchase_date=date(2026, 1, 1),
    )
    asset_service.dispose_asset(
        asset=asset, kind=DisposalKind.SCRAP, disposal_date=date(2026, 6, 30)
    )
    report = asset_service.register_report(status=AssetStatus.IN_USE)
    assert len(report["rows"]) == 1
    assert report["rows"][0]["name"] == "Still here"
