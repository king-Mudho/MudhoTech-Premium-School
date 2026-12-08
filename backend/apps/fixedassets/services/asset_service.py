"""
The asset register — registering, transferring and disposing of assets.

BR-FAS-010  An asset code is unique and allocated from a sequence.
BR-FAS-011  An asset is never hard-deleted.
BR-FAS-012  Disposal records the gain or loss against net book value.
BR-FAS-013  A disposed asset stops depreciating.
BR-FAS-014  A disposal posts to the ledger.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.core.fields import ZERO
from apps.fixedassets.models import (
    Asset,
    AssetDisposal,
    AssetStatus,
    DisposalKind,
)
from apps.fixedassets.services.depreciation_service import (
    FixedAssetError,
    accumulated_depreciation,
    impaired_to_date,
)

QUANTUM = Decimal("0.0001")

#: Well-known accounts a disposal needs, beyond the category's own wiring.
DISPOSAL_PROCEEDS_ACCOUNT = "1000"  # Cash on hand
GAIN_ON_DISPOSAL_ACCOUNT = "4200"  # Other income
LOSS_ON_DISPOSAL_ACCOUNT = "5400"  # Repairs and maintenance / other expense
#: Where an acquisition is credited when the buyer does not say.
DEFAULT_FUNDING_ACCOUNT = "2000"  # Accounts payable


def _account(code):
    from apps.finance.models import Account

    account = Account.objects.filter(code=code, is_active=True).first()
    if account is None:
        raise FixedAssetError(
            "chart_not_configured",
            f"Account {code} is missing from the chart of accounts.",
        )
    return account


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


@transaction.atomic
def register_asset(
    *,
    name,
    category,
    cost,
    purchase_date,
    in_service_date=None,
    code=None,
    residual_value=ZERO,
    method=None,
    funded_from=None,
    user=None,
    **extra,
) -> Asset:
    """
    Add an asset to the register.

    The code comes from a sequence when not supplied. Legacy's `asset_code` was
    free text with no uniqueness constraint, so two assets could share one.
    """
    from apps.schoolsettings.services import numbering_service

    cost = _q(cost)
    residual_value = _q(residual_value)
    if cost <= ZERO:
        raise FixedAssetError("cost_not_positive", "An asset's cost must be above zero.")
    if residual_value > cost:
        raise FixedAssetError(
            "residual_above_cost",
            "The residual value cannot exceed the cost — every charge would be negative.",
        )

    in_service_date = in_service_date or purchase_date
    if in_service_date < purchase_date:
        raise FixedAssetError(
            "in_service_before_purchase",
            "An asset cannot enter service before it was bought.",
        )

    asset = Asset.objects.create(
        code=code or numbering_service.allocate("asset_code"),
        name=name,
        category=category,
        cost=cost,
        residual_value=residual_value,
        purchase_date=purchase_date,
        in_service_date=in_service_date,
        method=method,
        created_by=user,
        updated_by=user,
        **extra,
    )

    # Capitalise it: put the cost on the balance sheet.
    #
    # Whether the ledger is involved at all is decided by the category's wiring —
    # an unwired category gives a register that works standalone, a wired one
    # gives full GL integration. That single switch has to govern acquisition as
    # well as depreciation and disposal, because those two *credit* the asset and
    # accumulated depreciation accounts. Without the opening debit, an asset
    # account could only ever go negative.
    if category.asset_account_id:
        _capitalise(asset=asset, funded_from=funded_from, user=user)

    return asset


def _capitalise(*, asset, funded_from=None, user=None):
    """Dr the asset account, Cr wherever the money came from."""
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    credit_account = funded_from or _account(DEFAULT_FUNDING_ACCOUNT)
    try:
        entry = posting_service.create_entry(
            entry_date=asset.purchase_date,
            narration=f"Acquisition of {asset.code} {asset.name}"[:400],
            reference=asset.code,
            lines=[
                {
                    "account": asset.category.asset_account,
                    "debit": asset.cost,
                    "description": f"{asset.code} at cost",
                    "sequence": 0,
                },
                {
                    "account": credit_account,
                    "credit": asset.cost,
                    "description": f"Funding for {asset.code}",
                    "sequence": 1,
                },
            ],
            user=user,
        )
    except FinanceError as exc:
        raise FixedAssetError(exc.code, exc.message) from exc

    asset.acquisition_entry = entry
    asset.save(update_fields=["acquisition_entry", "updated_at"])
    return entry


@transaction.atomic
def transfer_asset(*, asset, department=None, custodian=None, location=None, user=None):
    """
    Move an asset between departments, custodians or locations.

    Legacy stored `department`, `employee` and `supplier` as `varchar` name
    strings on the asset row and overwrote them in place, so there was no record
    of who had held an item.
    """
    fields = []
    if department is not None:
        asset.department = department
        fields.append("department")
    if custodian is not None:
        asset.custodian = custodian
        fields.append("custodian")
    if location is not None:
        asset.location = location
        fields.append("location")
    if not fields:
        return asset

    asset.updated_by = user
    asset.save(update_fields=[*fields, "updated_by", "updated_at"])
    return asset


@transaction.atomic
def dispose_asset(
    *, asset, kind, disposal_date, proceeds=ZERO, note="", post=True, user=None
) -> AssetDisposal:
    """
    Take an asset off the register, recognising the gain or loss.

        proceeds − (cost − accumulated depreciation) = gain, or loss if negative

    Legacy had no disposal at all. `Asset::delete($id)` hard-deleted the row,
    taking its purchase cost and history with it — and had the ledger ever
    received anything, it would have been left permanently overstated.
    """
    proceeds = _q(proceeds)
    if proceeds < ZERO:
        raise FixedAssetError("negative_proceeds", "Proceeds cannot be negative.")
    # BR-FAS-019. Locked and re-read: a second disposal from an older copy
    # failed on the one-disposal constraint with a server error.
    asset = Asset.objects.select_for_update().select_related("category").get(pk=asset.pk)
    if asset.status != AssetStatus.IN_USE:
        raise FixedAssetError(
            "already_disposed", f"{asset.code} is already {asset.get_status_display().lower()}."
        )
    if disposal_date < asset.purchase_date:
        raise FixedAssetError(
            "disposal_before_purchase",
            "An asset cannot be disposed of before it was bought.",
        )
    if kind != DisposalKind.SALE and proceeds > ZERO:
        raise FixedAssetError(
            "proceeds_without_sale",
            "Only a sale has proceeds. Record a scrap or write-off with none.",
        )

    # BR-FAS-020. Depreciation already posted past this date would stay on the
    # books for days the school no longer held the asset.
    from apps.fixedassets.models import DepreciationRunStatus

    charged_to = (
        asset.depreciation_charges.filter(run__status=DepreciationRunStatus.POSTED)
        .order_by("-run__period_end")
        .values_list("run__period_end", flat=True)
        .first()
    )
    if charged_to is not None and disposal_date < charged_to:
        raise FixedAssetError(
            "disposal_before_posted_depreciation",
            f"{asset.code} has depreciation posted to {charged_to}. "
            "A disposal cannot be dated before that.",
        )

    # BR-FAS-018. Everything charged against the asset: depreciation and
    # impairment both sit in accumulated depreciation, so both come out on
    # disposal. Leaving impairment out counted it again as a loss and stranded
    # it in that account.
    accumulated = accumulated_depreciation(asset) + impaired_to_date(asset)
    disposal = AssetDisposal.objects.create(
        asset=asset,
        kind=kind,
        disposal_date=disposal_date,
        proceeds=proceeds,
        accumulated_at_disposal=accumulated,
        note=note,
        created_by=user,
        updated_by=user,
    )

    asset.status = (
        AssetStatus.WRITTEN_OFF if kind == DisposalKind.WRITE_OFF else AssetStatus.DISPOSED
    )
    asset.updated_by = user
    asset.save(update_fields=["status", "updated_by", "updated_at"])

    # Only unwind the ledger if the cost went onto it in the first place. An
    # asset in an unwired category has a register entry and its own depreciation
    # figures, but no GL presence — crediting the asset account for it would
    # drive that account negative.
    if post and asset.acquisition_entry_id:
        _post_disposal(disposal=disposal, user=user)

    return disposal


def _post_disposal(*, disposal, user=None):
    """
    Remove the asset and its accumulated depreciation from the books, bank the
    proceeds, and recognise the difference.

        Dr Cash                       proceeds
        Dr Accumulated Depreciation   accumulated to date
        Dr Loss on disposal           if the books said it was worth more
            Cr Asset account          original cost
            Cr Gain on disposal       if it sold for more than book value
    """
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    asset = disposal.asset
    category = asset.category
    if not category.asset_account_id or not category.accumulated_depreciation_account_id:
        raise FixedAssetError(
            "category_not_wired",
            f"{category.code} has no asset or accumulated depreciation account set. "
            "Set them before disposing of its assets.",
        )

    nbv = disposal.net_book_value
    gain = disposal.gain_or_loss

    lines = []
    if disposal.proceeds > ZERO:
        lines.append(
            {
                "account": _account(DISPOSAL_PROCEEDS_ACCOUNT),
                "debit": disposal.proceeds,
                "description": f"Proceeds — {asset.code}",
            }
        )
    if disposal.accumulated_at_disposal > ZERO:
        lines.append(
            {
                "account": category.accumulated_depreciation_account,
                "debit": disposal.accumulated_at_disposal,
                "description": f"Accumulated depreciation removed — {asset.code}",
            }
        )
    if gain < ZERO:
        lines.append(
            {
                "account": _account(LOSS_ON_DISPOSAL_ACCOUNT),
                "debit": -gain,
                "description": f"Loss on disposal — {asset.code}",
            }
        )

    lines.append(
        {
            "account": category.asset_account,
            "credit": asset.cost,
            "description": f"Asset removed at cost — {asset.code}",
        }
    )
    if gain > ZERO:
        lines.append(
            {
                "account": _account(GAIN_ON_DISPOSAL_ACCOUNT),
                "credit": gain,
                "description": f"Gain on disposal — {asset.code}",
            }
        )

    for index, line in enumerate(lines):
        line["sequence"] = index

    try:
        entry = posting_service.create_entry(
            entry_date=disposal.disposal_date,
            narration=(
                f"{disposal.get_kind_display()} of {asset.code} {asset.name} "
                f"(NBV {nbv})"
            )[:400],
            reference=asset.code,
            lines=lines,
            user=user,
        )
    except FinanceError as exc:
        raise FixedAssetError(exc.code, exc.message) from exc

    disposal.journal_entry = entry
    disposal.save(update_fields=["journal_entry", "updated_at"])
    return entry


def register_report(*, category=None, status=None, as_of=None):
    """
    The asset register with net book value — the report legacy's `listing` view
    tried to produce from `varchar` columns.
    """
    assets = (
        Asset.objects.select_related("category", "department", "custodian", "method")
        .order_by("code")
    )
    if category is not None:
        assets = assets.filter(category=category)
    if status:
        assets = assets.filter(status=status)

    rows = []
    total_cost = ZERO
    total_accumulated = ZERO
    total_impaired = ZERO
    for asset in assets:
        accumulated = accumulated_depreciation(asset)
        # BR-FAS-018. The book value is net of impairment too.
        impaired = impaired_to_date(asset)
        rows.append(
            {
                "id": asset.pk,
                "code": asset.code,
                "name": asset.name,
                "category": asset.category.name,
                "status": asset.status,
                "purchase_date": asset.purchase_date,
                "cost": asset.cost,
                "accumulated_depreciation": accumulated,
                "impairment": impaired,
                "net_book_value": asset.cost - accumulated - impaired,
                "department": asset.department.name if asset.department_id else None,
                "custodian": (
                    asset.custodian.full_name if asset.custodian_id else None
                ),
                "location": asset.location,
            }
        )
        total_cost += asset.cost
        total_accumulated += accumulated
        total_impaired += impaired

    return {
        "as_of": as_of,
        "rows": rows,
        "total_cost": total_cost,
        "total_accumulated_depreciation": total_accumulated,
        "total_impairment": total_impaired,
        "total_net_book_value": total_cost - total_accumulated - total_impaired,
    }
