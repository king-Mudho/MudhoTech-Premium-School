"""
Depreciation.

This replaces `Book_depreciation::calculate()`, which the Blueprint marked
UNKNOWN-2 and decided to **Preserve** as a data-driven design. Having located it,
that decision is wrong and is overridden here — see the note at the top of
`apps/fixedassets/models.py` for the full finding. In short: legacy stored the
chosen method on the row and then never read any of its parameters, so every
basis produced the same number, and that number came from arithmetic that
divided a per-day rate by thirty to get a "month".

BR-FAS-001  The method's basis determines the calculation.
BR-FAS-002  An asset never depreciates below its residual value.
BR-FAS-003  Depreciation starts on the in-service date, not the purchase date.
BR-FAS-004  A charge is pro-rated by days when a period is partial.
BR-FAS-005  A disposed asset is not depreciated.
BR-FAS-006  Accumulated depreciation comes from posted charges, never recomputed.
BR-FAS-007  A run covers the whole register, once per period.
BR-FAS-008  Posting a run writes one balanced journal entry.
"""

from __future__ import annotations

from datetime import date as date_type
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.fixedassets.models import (
    Asset,
    AssetStatus,
    DepreciationBasis,
    DepreciationCharge,
    DepreciationRun,
    DepreciationRunStatus,
)

QUANTUM = Decimal("0.0001")
DAYS_PER_YEAR = Decimal("365")


class FixedAssetError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def accumulated_depreciation(asset: Asset, *, before_run=None) -> Decimal:
    """
    What has been charged against this asset so far, from **posted** runs.

    BR-FAS-006. Legacy recomputed net book value from scratch on every screen
    load and stored the answer in a `varchar(100)`, so two runs disagreed and
    neither superseded the other.
    """
    charges = DepreciationCharge.objects.filter(
        asset=asset, run__status=DepreciationRunStatus.POSTED
    )
    if before_run is not None:
        charges = charges.filter(run__period_end__lt=before_run.period_start)
    return charges.aggregate(total=Sum("amount"))["total"] or ZERO


def impaired_to_date(asset: Asset) -> Decimal:
    """
    What has been written off this asset by impairment.

    Local import: `impairment_service` depends on this module, so the reverse
    dependency is resolved at call time rather than at import time.
    """
    from apps.fixedassets.services import impairment_service

    return impairment_service.impaired_to_date(asset)


def net_book_value(asset: Asset, *, as_of=None) -> Decimal:
    """
    Cost less everything charged against the asset — depreciation **and**
    impairment.

    Module 26 added impairment. Leaving it out here would have shown an impaired
    asset at its un-impaired book value on the register and in the disposal
    gain/loss.
    """
    return asset.cost - accumulated_depreciation(asset) - impaired_to_date(asset)


def _days_in_service(asset: Asset, period_start, period_end) -> int:
    """
    How many days of the period this asset was actually in service.

    BR-FAS-003/004. Legacy used the days **elapsed since purchase** as the
    denominator of its rate, so the charge shrank the longer you left it before
    running the calculation.
    """
    start = max(asset.in_service_date, period_start)
    end = period_end
    if hasattr(asset, "disposal") and asset.disposal.disposal_date < end:
        end = asset.disposal.disposal_date
    if end < start:
        return 0
    return (end - start).days + 1


def charge_for(
    asset: Asset,
    *,
    period_start: date_type,
    period_end: date_type,
    units_used: Decimal | None = None,
    opening_accumulated: Decimal | None = None,
) -> dict:
    """
    What one asset should be charged for one period.

    Returns a dict rather than writing anything, so the same calculation can be
    previewed on screen and used by the run without drifting apart.
    """
    method = asset.effective_method
    if method is None:
        return {"amount": ZERO, "reason": "no_method", "units_used": None}
    if asset.status != AssetStatus.IN_USE:
        # BR-FAS-005
        return {"amount": ZERO, "reason": "not_in_use", "units_used": None}

    opening = (
        opening_accumulated
        if opening_accumulated is not None
        else accumulated_depreciation(asset)
    )

    # BR-FAS-002 — the ceiling. Once cost less accumulated reaches the residual
    # value there is nothing left to write off. Legacy had no such cap, so an
    # asset depreciated past its scrap value indefinitely.
    #
    # An impairment has already written part of that amount off, so it reduces
    # what is left to depreciate. Without this an impaired asset would keep
    # charging against the original cost and end up below its residual value.
    remaining = asset.depreciable_amount - opening - impaired_to_date(asset)
    if remaining <= ZERO:
        return {"amount": ZERO, "reason": "fully_depreciated", "units_used": None}

    days = _days_in_service(asset, period_start, period_end)
    if days <= 0:
        return {"amount": ZERO, "reason": "not_yet_in_service", "units_used": None}

    basis = method.basis
    if basis == DepreciationBasis.STRAIGHT_LINE:
        # An equal share of the depreciable amount for each year of life.
        if method.annual_rate:
            annual = asset.depreciable_amount * method.annual_rate / Decimal(100)
        else:
            annual = asset.depreciable_amount / Decimal(method.useful_life_years)
        amount = annual * Decimal(days) / DAYS_PER_YEAR

    elif basis == DepreciationBasis.REDUCING_BALANCE:
        # A percentage of what the asset is still worth, so the charge falls
        # each year. Applied to net book value, not to cost — and net of any
        # impairment (BR-FAS-018), which is as much a charge against it.
        nbv = asset.cost - opening - impaired_to_date(asset)
        annual = nbv * method.annual_rate / Decimal(100)
        amount = annual * Decimal(days) / DAYS_PER_YEAR

    elif basis == DepreciationBasis.UNITS_OF_PRODUCTION:
        # Wear, not time — so this one is not pro-rated by days.
        if units_used is None:
            raise FixedAssetError(
                "units_required",
                f"{asset.code} uses units of production. Record the units used "
                "for this period before running depreciation.",
            )
        if method.total_units is None or method.total_units <= ZERO:
            raise FixedAssetError(
                "method_misconfigured",
                f"{method.name} has no expected lifetime output.",
            )
        amount = asset.depreciable_amount * Decimal(units_used) / method.total_units

    else:  # pragma: no cover - the choices are exhaustive
        raise FixedAssetError("unknown_basis", f"Unknown basis {basis}.")

    # A first-year allowance, charged once, in the period the asset enters
    # service. Legacy stored `initial_percentage` and hardcoded the result to 0.
    if method.initial_allowance_percent > ZERO and (
        period_start <= asset.in_service_date <= period_end
    ):
        amount += asset.cost * method.initial_allowance_percent / Decimal(100)

    amount = _q(amount)
    if amount > remaining:
        # Never overshoot the residual value in the final period.
        amount = _q(remaining)

    return {
        "amount": max(amount, ZERO),
        "reason": None,
        "units_used": units_used,
    }


def preview_run(*, period_start, period_end, units_by_asset=None):
    """
    What a run would charge, without writing anything.

    Assets whose charge would be zero are still listed, with the reason — an
    operator needs to know *why* something is not depreciating.
    """
    units_by_asset = units_by_asset or {}
    rows = []
    total = ZERO

    assets = (
        Asset.objects.select_related("category__default_method", "method")
        .filter(status=AssetStatus.IN_USE)
        .order_by("code")
    )
    for asset in assets:
        result = charge_for(
            asset,
            period_start=period_start,
            period_end=period_end,
            units_used=units_by_asset.get(asset.pk),
        )
        opening = accumulated_depreciation(asset)
        impaired = impaired_to_date(asset)
        rows.append(
            {
                "asset_id": asset.pk,
                "code": asset.code,
                "name": asset.name,
                "category": asset.category.name,
                "method": asset.effective_method.name if asset.effective_method else None,
                "cost": asset.cost,
                "opening_accumulated": opening,
                "amount": result["amount"],
                "closing_accumulated": opening + result["amount"],
                "net_book_value": asset.cost - opening - impaired - result["amount"],
                "reason": result["reason"],
            }
        )
        total += result["amount"]

    return {
        "period_start": period_start,
        "period_end": period_end,
        "rows": rows,
        "total": total,
    }


@transaction.atomic
def create_run(*, period_start, period_end, units_by_asset=None, note="", user=None):
    """
    Calculate and store a draft run across the whole register.

    BR-FAS-007 — one run per period, for every asset. Legacy calculated one asset
    at a time from a screen, so the register was never depreciated as a whole and
    nothing recorded which assets had been done.
    """
    if period_end < period_start:
        raise FixedAssetError("period_reversed", "The period ends before it starts.")
    if DepreciationRun.objects.filter(
        period_start=period_start, period_end=period_end
    ).exists():
        raise FixedAssetError(
            "run_exists", "A run for that period already exists."
        )
    overlapping = DepreciationRun.objects.filter(
        status=DepreciationRunStatus.POSTED,
        period_start__lte=period_end,
        period_end__gte=period_start,
    ).first()
    if overlapping:
        # Overlapping periods would charge the same days twice.
        raise FixedAssetError(
            "period_overlaps",
            f"{overlapping} is already posted and overlaps this period.",
        )

    run = DepreciationRun.objects.create(
        period_start=period_start,
        period_end=period_end,
        note=note,
        created_by=user,
        updated_by=user,
    )

    units_by_asset = units_by_asset or {}
    assets = (
        Asset.objects.select_related("category__default_method", "method")
        .filter(status=AssetStatus.IN_USE)
        .order_by("code")
    )
    charges = []
    for asset in assets:
        method = asset.effective_method
        if method is None:
            continue
        result = charge_for(
            asset,
            period_start=period_start,
            period_end=period_end,
            units_used=units_by_asset.get(asset.pk),
        )
        if result["amount"] <= ZERO:
            continue
        opening = accumulated_depreciation(asset)
        charges.append(
            DepreciationCharge(
                run=run,
                asset=asset,
                method=method,
                opening_accumulated=opening,
                amount=result["amount"],
                closing_accumulated=opening + result["amount"],
                units_used=result["units_used"],
            )
        )
    DepreciationCharge.objects.bulk_create(charges)
    return run


@transaction.atomic
def post_run(*, run: DepreciationRun, user=None) -> DepreciationRun:
    """
    Post a run to the General Ledger.

    BR-FAS-008 — Dr Depreciation Expense, Cr Accumulated Depreciation, one
    balanced entry with a line pair per category. Legacy posted nothing at all,
    despite `assettypes` carrying `accum_dep` and `dep_expenses` as GL account
    name strings.
    """
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    # BR-FAS-019. Work from the run as it stands, locked: a second click on
    # Post holding an older copy posted the same charges twice.
    given = run
    run = DepreciationRun.objects.select_for_update().get(pk=run.pk)
    if run.status == DepreciationRunStatus.POSTED:
        raise FixedAssetError("already_posted", "That run is already posted.")

    # Drafts are only checked against posted runs when created, so two drafts
    # over the same days could both be posted, charging those days twice.
    overlapping = (
        DepreciationRun.objects.filter(
            status=DepreciationRunStatus.POSTED,
            period_start__lte=run.period_end,
            period_end__gte=run.period_start,
        )
        .exclude(pk=run.pk)
        .first()
    )
    if overlapping:
        raise FixedAssetError(
            "period_overlaps",
            f"{overlapping} has been posted since this draft was made and covers "
            "some of the same days. Delete this draft.",
        )

    charges = list(
        run.charges.select_related(
            "asset__category__accumulated_depreciation_account",
            "asset__category__depreciation_expense_account",
        )
    )
    if not charges:
        raise FixedAssetError("run_is_empty", "That run has nothing to post.")

    # Each charge was worked out from what had been posted when the draft was
    # made. If another run has posted since, the figures are stale (and could
    # take an asset below its residual value), so the draft must be remade.
    stale = [
        charge.asset.code
        for charge in charges
        if accumulated_depreciation(charge.asset) != charge.opening_accumulated
    ]
    if stale:
        raise FixedAssetError(
            "run_out_of_date",
            "Depreciation has been posted since this draft was made for "
            + ", ".join(sorted(stale)[:10])
            + ". Delete this draft and create it again.",
        )

    # Group by category so the ledger carries one line pair per class of asset
    # rather than two lines per item.
    by_category = {}
    for charge in charges:
        category = charge.asset.category
        by_category.setdefault(category.pk, {"category": category, "total": ZERO})
        by_category[category.pk]["total"] += charge.amount

    unwired = [
        entry["category"].code
        for entry in by_category.values()
        if not entry["category"].is_postable
    ]
    if unwired:
        raise FixedAssetError(
            "category_not_wired",
            "These asset categories have no depreciation accounts set: "
            + ", ".join(sorted(unwired))
            + ". Set them before posting.",
        )

    lines = []
    for index, entry in enumerate(by_category.values()):
        category = entry["category"]
        lines.append(
            {
                "account": category.depreciation_expense_account,
                "debit": entry["total"],
                "description": f"Depreciation — {category.name}",
                "sequence": index * 2,
            }
        )
        lines.append(
            {
                "account": category.accumulated_depreciation_account,
                "credit": entry["total"],
                "description": f"Accumulated depreciation — {category.name}",
                "sequence": index * 2 + 1,
            }
        )

    try:
        entry = posting_service.create_entry(
            entry_date=run.period_end,
            narration=f"Depreciation {run.period_start} to {run.period_end}",
            reference=f"DEP-{run.pk}",
            lines=lines,
            user=user,
        )
    except FinanceError as exc:
        # Surface the ledger's own reason — closed period, missing fiscal period,
        # inactive account — rather than a generic failure.
        raise FixedAssetError(exc.code, exc.message) from exc

    run.status = DepreciationRunStatus.POSTED
    run.posted_at = timezone.now()
    run.posted_by = user
    run.journal_entry = entry
    run.updated_by = user
    run.save(
        update_fields=[
            "status",
            "posted_at",
            "posted_by",
            "journal_entry",
            "updated_by",
            "updated_at",
        ]
    )
    # Callers hold the object they passed in; keep it in step with the row.
    given.refresh_from_db()
    return given


@transaction.atomic
def delete_run(*, run: DepreciationRun) -> None:
    """Discard a draft run. A posted run is history and stays."""
    if run.status == DepreciationRunStatus.POSTED:
        raise FixedAssetError(
            "run_is_posted",
            "A posted run cannot be deleted. Reverse its journal entry instead.",
        )
    run.delete()
