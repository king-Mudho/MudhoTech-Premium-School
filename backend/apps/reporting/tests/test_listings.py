"""
Asset listings.

★ The three groupings legacy's sidebar linked to and never built —
`asset_type_listing`, `depreciation_method_listing` and
`physical_location_listing` had no controller method and no view file.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.fields import ZERO
from apps.fixedassets.models import Asset, AssetStatus
from apps.reporting.services import asset_listing_service
from apps.reporting.services.asset_listing_service import ListingError

pytestmark = pytest.mark.django_db


@pytest.fixture
def chair(asset_category, period):
    """A second asset, elsewhere, so grouping has something to separate."""
    return Asset.objects.create(
        code="FA-0002",
        name="Library chair",
        category=asset_category,
        method=asset_category.default_method,
        purchase_date=date(2026, 2, 1),
        in_service_date=date(2026, 2, 1),
        cost=Decimal("250.0000"),
        residual_value=ZERO,
        location="Library",
        status=AssetStatus.IN_USE,
    )


def test_grouping_by_category(desk, chair):
    result = asset_listing_service.asset_listing(group_by="category")

    assert result["group_label"] == "Category"
    assert len(result["groups"]) == 1
    assert result["groups"][0]["count"] == 2
    assert result["total_cost"] == Decimal("1250.0000")


def test_grouping_by_location(desk, chair):
    """★ `physical_location_listing`."""
    result = asset_listing_service.asset_listing(group_by="location")

    labels = [group["label"] for group in result["groups"]]
    assert labels == ["Library", "Staff room"]
    assert result["groups"][0]["cost"] == Decimal("250.0000")


def test_grouping_by_method(desk, chair):
    """★ `depreciation_method_listing`."""
    result = asset_listing_service.asset_listing(group_by="method")

    assert [group["label"] for group in result["groups"]] == [
        "Straight line 5 years"
    ]
    assert result["groups"][0]["count"] == 2


def test_an_asset_with_no_location_is_still_listed(desk, chair):
    """Grouped under a named bucket, not dropped."""
    chair.location = ""
    chair.save()

    result = asset_listing_service.asset_listing(group_by="location")

    labels = [group["label"] for group in result["groups"]]
    assert "No location recorded" in labels


def test_an_asset_with_no_method_is_still_listed(desk):
    desk.method = None
    desk.save()

    result = asset_listing_service.asset_listing(group_by="method")

    assert result["groups"][0]["label"] == "No method set"


def test_an_unknown_grouping_is_refused(desk):
    with pytest.raises(ListingError) as exc:
        asset_listing_service.asset_listing(group_by="colour")
    assert exc.value.code == "unknown_grouping"
    assert "category" in exc.value.message


def test_disposed_assets_are_left_out(desk, chair):
    """A listing is about what the school holds."""
    chair.status = AssetStatus.DISPOSED
    chair.save()

    result = asset_listing_service.asset_listing()

    assert result["total_assets"] == 1
    assert result["total_cost"] == Decimal("1000.0000")


def test_disposed_assets_can_be_asked_for(desk, chair):
    chair.status = AssetStatus.DISPOSED
    chair.save()

    result = asset_listing_service.asset_listing(status=AssetStatus.DISPOSED)

    assert result["total_assets"] == 1
    assert result["groups"][0]["rows"][0]["code"] == "FA-0002"


def test_book_value_is_cost_less_depreciation_and_impairment(desk):
    from apps.fixedassets.services import impairment_service

    impairment_service.impair(
        asset=desk,
        recoverable_amount=Decimal("600"),
        reason="Flood damage",
        impairment_date=date(2026, 6, 30),
    )

    result = asset_listing_service.asset_listing()
    row = result["groups"][0]["rows"][0]

    assert row["cost"] == Decimal("1000.0000")
    assert row["impairment"] == Decimal("400.0000")
    assert row["net_book_value"] == Decimal("600.0000")
    assert result["total_net_book_value"] == Decimal("600.0000")


def test_group_subtotals_add_up_to_the_total(desk, chair):
    chair.location = "Library"
    chair.save()

    result = asset_listing_service.asset_listing(group_by="location")

    assert sum(
        (group["cost"] for group in result["groups"]), ZERO
    ) == result["total_cost"]
    assert sum(group["count"] for group in result["groups"]) == result["total_assets"]


def test_an_empty_register_lists_nothing(chart, period):
    result = asset_listing_service.asset_listing()

    assert result["groups"] == []
    assert result["total_assets"] == 0
    assert result["total_cost"] == ZERO
