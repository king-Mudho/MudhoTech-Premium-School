"""
Asset impairment.

★ Module 10 recorded that legacy's depreciation calculation set
`$impairements = 0` and never computed it, and legacy's "Asset Impairments"
report was `balanceshe.php` copy-pasted with no data behind it. Impairment
existed as a variable set to zero and a menu link to a balance-sheet skeleton.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.fields import ZERO
from apps.fixedassets.models import AssetImpairment, AssetStatus
from apps.fixedassets.services import depreciation_service, impairment_service
from apps.fixedassets.services.depreciation_service import FixedAssetError

pytestmark = pytest.mark.django_db


def _impair(desk, amount=600, **kwargs):
    return impairment_service.impair(
        asset=desk,
        recoverable_amount=Decimal(str(amount)),
        reason=kwargs.pop("reason", "Flood damage to the staff room"),
        impairment_date=kwargs.pop("impairment_date", date(2026, 6, 30)),
        **kwargs,
    )


# ------------------------------------------------------------ ★ writing down


def test_an_impairment_records_the_loss(desk):
    impairment = _impair(desk)

    assert impairment.carrying_amount == Decimal("1000.0000")
    assert impairment.recoverable_amount == Decimal("600.0000")
    assert impairment.loss == Decimal("400.0000")
    assert impairment.reason == "Flood damage to the staff room"


def test_the_loss_is_snapshotted(desk):
    """
    ★ BR-FAS-016. The carrying amount is stored, not recomputed, so a later
    depreciation run cannot rewrite what was recognised.
    """
    impairment = _impair(desk)
    original = impairment.carrying_amount

    impairment.refresh_from_db()
    assert impairment.carrying_amount == original == Decimal("1000.0000")


def test_carrying_amount_falls_after_an_impairment(desk):
    assert impairment_service.carrying_amount(desk) == Decimal("1000.0000")

    _impair(desk)

    assert impairment_service.carrying_amount(desk) == Decimal("600.0000")


def test_net_book_value_reflects_the_impairment(desk):
    """
    ★ Module 10's `net_book_value()` knew only about depreciation. Leaving
    impairment out would have shown an impaired asset at its un-impaired value
    on the register and in any disposal gain or loss.
    """
    _impair(desk)

    assert depreciation_service.net_book_value(desk) == Decimal("600.0000")


def test_impairment_reduces_what_is_left_to_depreciate(desk):
    """
    ★ Otherwise an impaired asset keeps charging against the original cost and
    ends up written down below its residual value.
    """
    before = depreciation_service.charge_for(
        desk, period_start=date(2026, 1, 1), period_end=date(2026, 12, 31)
    )["amount"]

    _impair(desk, amount=100)

    after = depreciation_service.charge_for(
        desk, period_start=date(2026, 1, 1), period_end=date(2026, 12, 31)
    )["amount"]

    assert after < before
    assert after <= Decimal("100.0000"), "only the recoverable amount is left"


def test_two_impairments_accumulate(desk):
    _impair(desk, amount=600)
    _impair(desk, amount=250, impairment_date=date(2026, 7, 31))

    assert impairment_service.impaired_to_date(desk) == Decimal("750.0000")
    assert impairment_service.carrying_amount(desk) == Decimal("250.0000")


# ---------------------------------------------------------- ★ what is refused


def test_writing_an_asset_up_is_refused(desk):
    """★ An impairment only ever writes down. Writing up is a revaluation."""
    with pytest.raises(FixedAssetError) as exc:
        _impair(desk, amount=1500)
    assert exc.value.code == "not_an_impairment"
    assert "revaluation" in exc.value.message


def test_impairing_to_the_same_value_is_refused(desk):
    with pytest.raises(FixedAssetError) as exc:
        _impair(desk, amount=1000)
    assert exc.value.code == "not_an_impairment"


def test_a_reason_is_required(desk):
    with pytest.raises(FixedAssetError) as exc:
        _impair(desk, reason="   ")
    assert exc.value.code == "reason_required"


def test_a_negative_recoverable_amount_is_refused(desk):
    with pytest.raises(FixedAssetError) as exc:
        _impair(desk, amount=-5)
    assert exc.value.code == "recoverable_negative"


def test_a_future_impairment_is_refused(desk):
    with pytest.raises(FixedAssetError) as exc:
        _impair(desk, impairment_date=timezone.localdate() + timedelta(days=1))
    assert exc.value.code == "future_date"


def test_impairing_before_the_asset_was_in_service_is_refused(desk):
    with pytest.raises(FixedAssetError) as exc:
        _impair(desk, impairment_date=date(2025, 12, 1))
    assert exc.value.code == "before_in_service"


def test_a_disposed_asset_cannot_be_impaired(desk):
    desk.status = AssetStatus.DISPOSED
    desk.save()

    with pytest.raises(FixedAssetError) as exc:
        _impair(desk)
    assert exc.value.code == "asset_not_in_use"


# ------------------------------------------------------------ ★ the posting


def test_an_impairment_posts_to_the_ledger(desk, chart):
    """
    ★ BR-FAS-017. Dr Impairment Loss, Cr Accumulated Depreciation. Legacy posted
    nothing at all — impairment was a variable set to zero.
    """
    impairment = _impair(desk)

    assert impairment.journal_entry is not None
    lines = list(impairment.journal_entry.lines.select_related("account"))
    by_code = {line.account.code: line for line in lines}

    assert by_code["5800"].debit == Decimal("400.0000")
    assert by_code["1600"].credit == Decimal("400.0000")


def test_the_impairment_is_a_non_cash_charge(desk, chart, period):
    """
    ★ It flows into the cash flow statement as an add-back with no special case:
    `5800` carries `is_non_cash_charge`, `1600` carries `non_cash`.
    """
    from apps.reporting.services import cashflow_service

    _impair(desk)

    result = cashflow_service.cash_flow_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )

    assert result["operating"]["non_cash_total"] == Decimal("400.0000")
    assert result["operating"]["total"] == ZERO
    assert result["reconciles"] is True


def test_an_unwired_category_cannot_post(desk, asset_category):
    asset_category.accumulated_depreciation_account = None
    asset_category.save()

    with pytest.raises(FixedAssetError) as exc:
        _impair(desk)
    assert exc.value.code == "category_not_wired"


def test_nothing_is_recorded_when_the_posting_fails(desk, asset_category):
    """The write-down and its posting are one transaction."""
    asset_category.accumulated_depreciation_account = None
    asset_category.save()

    with pytest.raises(FixedAssetError):
        _impair(desk)

    assert AssetImpairment.objects.count() == 0


# ------------------------------------------------------------- ★ the report


def test_the_impairment_report(desk):
    _impair(desk)

    result = impairment_service.impairment_report()

    assert result["total"] == 1
    row = result["rows"][0]
    assert row["asset_code"] == "FA-0001"
    assert row["loss"] == Decimal("400.0000")
    assert row["posted"] is True
    assert result["total_loss"] == Decimal("400.0000")


def test_the_report_filters_by_date(desk):
    _impair(desk, impairment_date=date(2026, 6, 30))

    assert impairment_service.impairment_report(
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31)
    )["total"] == 1
    assert impairment_service.impairment_report(
        date_from=date(2026, 7, 1)
    )["total"] == 0


def test_the_report_is_empty_when_nothing_is_impaired(desk):
    result = impairment_service.impairment_report()

    assert result["total"] == 0
    assert result["total_loss"] == ZERO
