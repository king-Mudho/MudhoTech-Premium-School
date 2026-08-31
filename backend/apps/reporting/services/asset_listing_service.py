"""
Assets grouped by category, depreciation method or location.

★ These are the three reports legacy's sidebar linked to and never built:

    admin/fixedassetsreports/asset_type_listing
    admin/fixedassetsreports/depreciation_method_listing
    admin/fixedassetsreports/physical_location_listing

`Fixedassetsreports.php` defines four methods; the sidebar links seven. These
three have no controller method and no view file, so each is a plain 404 reached
from the menu.

The four that do exist are the **balance sheet view copy-pasted** — `book.php`,
`tax.php`, `asset_impairments.php` and `asset_listings.php` are `balanceshe.php`
with a heading, a box title and a form action changed — and the controller
passes them no data and handles no POST, so they render a balance-sheet skeleton
over undefined variables.

All seven menu entries are broken, in two different ways.

BR-RPT-006  A listing groups by a real column, not by a name string.
"""

from __future__ import annotations

from apps.core.fields import ZERO
from apps.fixedassets.models import Asset, AssetStatus
from apps.fixedassets.services import depreciation_service


#: What a listing may be grouped by, and how to read the group off an asset.
#: Legacy's `assettypes` held its GL accounts as **name strings**, and the three
#: listings that would have used them were never written.
GROUPINGS = {
    "category": {
        "label": "Category",
        "select": ("category",),
        "key": lambda asset: (
            asset.category_id,
            f"{asset.category.code} {asset.category.name}",
        ),
    },
    "method": {
        "label": "Depreciation method",
        "select": ("method",),
        "key": lambda asset: (
            asset.method_id,
            asset.method.name if asset.method_id else "No method set",
        ),
    },
    "location": {
        "label": "Location",
        "select": (),
        "key": lambda asset: (
            asset.location or "",
            asset.location or "No location recorded",
        ),
    },
    "department": {
        "label": "Department",
        "select": ("department",),
        "key": lambda asset: (
            asset.department_id,
            asset.department.name if asset.department_id else "No department set",
        ),
    },
}


class ListingError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def asset_listing(*, group_by="category", status=None, as_of=None):
    """
    Every asset, grouped, with cost, depreciation, impairment and book value.

    The groups a school actually asks for — "what have we got, and where is it?"
    — which is precisely what the three dead menu entries were named after.
    """
    if group_by not in GROUPINGS:
        raise ListingError(
            "unknown_grouping",
            f"Cannot group by '{group_by}'. Choose one of: "
            + ", ".join(sorted(GROUPINGS)),
        )

    grouping = GROUPINGS[group_by]
    queryset = Asset.objects.select_related(
        "category", "method", "department"
    ).order_by("code")
    if status:
        queryset = queryset.filter(status=status)
    else:
        # A listing is about what the school holds, so disposed assets are out
        # unless asked for.
        queryset = queryset.filter(status=AssetStatus.IN_USE)

    groups: dict = {}
    for asset in queryset:
        key, label = grouping["key"](asset)
        bucket = groups.setdefault(
            key, {"key": key, "label": label, "rows": [], "count": 0}
        )
        accumulated = depreciation_service.accumulated_depreciation(asset)
        impaired = depreciation_service.impaired_to_date(asset)
        bucket["rows"].append(
            {
                "code": asset.code,
                "name": asset.name,
                "serial_number": asset.serial_number,
                "location": asset.location,
                "purchase_date": asset.purchase_date,
                "cost": asset.cost,
                "accumulated_depreciation": accumulated,
                "impairment": impaired,
                "net_book_value": asset.cost - accumulated - impaired,
                "status": asset.status,
            }
        )
        bucket["count"] += 1

    rows = []
    for bucket in groups.values():
        bucket["cost"] = sum((row["cost"] for row in bucket["rows"]), ZERO)
        bucket["accumulated_depreciation"] = sum(
            (row["accumulated_depreciation"] for row in bucket["rows"]), ZERO
        )
        bucket["impairment"] = sum((row["impairment"] for row in bucket["rows"]), ZERO)
        bucket["net_book_value"] = sum(
            (row["net_book_value"] for row in bucket["rows"]), ZERO
        )
        rows.append(bucket)

    rows.sort(key=lambda bucket: str(bucket["label"]))

    return {
        "group_by": group_by,
        "group_label": grouping["label"],
        "as_of": as_of,
        "groups": rows,
        "total_assets": sum(bucket["count"] for bucket in rows),
        "total_cost": sum((bucket["cost"] for bucket in rows), ZERO),
        "total_accumulated_depreciation": sum(
            (bucket["accumulated_depreciation"] for bucket in rows), ZERO
        ),
        "total_impairment": sum((bucket["impairment"] for bucket in rows), ZERO),
        "total_net_book_value": sum(
            (bucket["net_book_value"] for bucket in rows), ZERO
        ),
    }
