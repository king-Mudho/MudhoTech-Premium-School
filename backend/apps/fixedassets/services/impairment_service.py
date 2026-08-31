"""
Writing an asset down below its carrying amount.

★ The gap module 10 recorded and left. Legacy's depreciation calculation set
`$impairements = 0` and never computed it, and the "Asset Impairments" menu
entry loaded `asset_impairments.php` — which is `balanceshe.php` copy-pasted,
fed no data by a controller that handles no POST. Impairment existed as a
variable set to zero and a menu link to a balance-sheet skeleton.

BR-FAS-015  An impairment writes an asset down to a recoverable amount below its
            carrying amount, and never up.
BR-FAS-016  The loss is snapshotted, so later depreciation cannot rewrite it.
BR-FAS-017  An impairment posts to the ledger as a non-cash charge.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.fixedassets.models import AssetImpairment, AssetStatus
from apps.fixedassets.services.depreciation_service import (
    FixedAssetError,
    accumulated_depreciation,
)

QUANTUM = Decimal("0.0001")

#: Where the loss lands. The credit side is the category's accumulated
#: depreciation account, so the write-down sits with the other charges against
#: the asset rather than reducing cost.
IMPAIRMENT_LOSS_ACCOUNT = "5800"


def _q(value) -> Decimal:
    return Decimal(value).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def carrying_amount(asset, *, as_of=None) -> Decimal:
    """
    What the books say the asset is worth: cost less everything charged against
    it — depreciation **and** any earlier impairment.
    """
    return asset.cost - accumulated_depreciation(asset) - impaired_to_date(asset)


def impaired_to_date(asset) -> Decimal:
    """Everything written off this asset by impairment, ever."""
    return asset.impairments.aggregate(total=Sum("loss"))["total"] or ZERO


@transaction.atomic
def impair(
    *, asset, recoverable_amount, reason, impairment_date=None, user=None
) -> AssetImpairment:
    """
    ★ BR-FAS-015/016. Recognise the loss now, and snapshot what it was measured
    against.
    """
    impairment_date = impairment_date or timezone.localdate()
    recoverable_amount = _q(recoverable_amount)

    if not reason.strip():
        raise FixedAssetError(
            "reason_required", "Say why the asset is being written down."
        )
    if recoverable_amount < ZERO:
        raise FixedAssetError(
            "recoverable_negative", "A recoverable amount cannot be negative."
        )
    if asset.status != AssetStatus.IN_USE:
        raise FixedAssetError(
            "asset_not_in_use",
            f"{asset.code} is {asset.get_status_display().lower()} and cannot be impaired.",
        )
    if impairment_date < asset.in_service_date:
        raise FixedAssetError(
            "before_in_service",
            "An asset cannot be impaired before it was in service.",
        )
    if impairment_date > timezone.localdate():
        raise FixedAssetError(
            "future_date", "An impairment cannot be dated in the future."
        )

    carrying = carrying_amount(asset)
    if recoverable_amount >= carrying:
        # ★ An impairment only ever writes down. Writing an asset *up* is a
        # revaluation, which is a different decision with different rules.
        raise FixedAssetError(
            "not_an_impairment",
            f"{asset.code} is carried at {carrying}. An impairment must be "
            "below that; writing an asset up is a revaluation, not an impairment.",
        )

    loss = _q(carrying - recoverable_amount)

    impairment = AssetImpairment.objects.create(
        asset=asset,
        impairment_date=impairment_date,
        recoverable_amount=recoverable_amount,
        carrying_amount=carrying,
        loss=loss,
        reason=reason.strip(),
        created_by=user,
        updated_by=user,
    )
    _post(impairment=impairment, user=user)
    return impairment


def _post(*, impairment, user=None):
    """
    ★ BR-FAS-017. Dr Impairment Loss, Cr Accumulated Depreciation.

    Both sides are non-cash, so the cash flow statement adds the charge back
    without needing to know impairment exists — `5800` carries
    `is_non_cash_charge` and `1600` carries `cash_flow_section='non_cash'`.
    """
    from apps.finance.models import Account
    from apps.finance.services import posting_service

    category = impairment.asset.category
    if not category.is_postable:
        raise FixedAssetError(
            "category_not_wired",
            f"{category.code} has no accumulated depreciation account set.",
        )

    loss_account = Account.objects.filter(code=IMPAIRMENT_LOSS_ACCOUNT).first()
    if loss_account is None:
        raise FixedAssetError(
            "no_impairment_account",
            f"Account {IMPAIRMENT_LOSS_ACCOUNT} (Impairment Loss) does not exist.",
        )

    # `create_entry` posts by default — there is no second step.
    entry = posting_service.create_entry(
        entry_date=impairment.impairment_date,
        narration=f"Impairment — {impairment.asset.code} {impairment.asset.name}",
        lines=[
            {
                "account": loss_account,
                "debit": impairment.loss,
                "description": impairment.reason[:200],
            },
            {
                "account": category.accumulated_depreciation_account,
                "credit": impairment.loss,
                "description": f"Impairment — {impairment.asset.code}",
            },
        ],
        user=user,
    )

    impairment.journal_entry = entry
    impairment.save(update_fields=["journal_entry", "updated_at"])
    return entry


def impairment_report(*, date_from=None, date_to=None, asset=None):
    """
    ★ Assets written down, and by how much — the report legacy linked to and
    never built.
    """
    queryset = AssetImpairment.objects.select_related(
        "asset", "asset__category"
    ).all()
    if date_from:
        queryset = queryset.filter(impairment_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(impairment_date__lte=date_to)
    if asset is not None:
        queryset = queryset.filter(asset=asset)

    rows = [
        {
            "id": impairment.pk,
            "asset_code": impairment.asset.code,
            "asset_name": impairment.asset.name,
            "category": impairment.asset.category.name,
            "impairment_date": impairment.impairment_date,
            "carrying_amount": impairment.carrying_amount,
            "recoverable_amount": impairment.recoverable_amount,
            "loss": impairment.loss,
            "reason": impairment.reason,
            "posted": impairment.journal_entry_id is not None,
        }
        for impairment in queryset
    ]

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": len(rows),
        "total_loss": sum((row["loss"] for row in rows), ZERO),
    }
