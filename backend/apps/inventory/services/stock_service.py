"""
Stock: receiving, issuing, returning, valuing.

BR-INV-001  A movement's direction comes from its kind, never from a character.
BR-INV-002  Stock on hand is the sum of signed movements, never a stored figure.
BR-INV-003  Stock cannot go negative.
BR-INV-004  "Still out" is derived from what has come back, not from a flag.
BR-INV-005  Due date and return date are separate fields.
BR-INV-006  A return cannot exceed what was issued.
BR-INV-007  Issuing writes the movement that removes the stock, atomically.
BR-INV-008  A movement is not dated in the future.
BR-INV-009  Stock is issued only to current staff, and received only into open stores.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.inventory.models import (
    INBOUND_KINDS,
    Item,
    ItemIssue,
    MovementKind,
    StockMovement,
    Store,
)

QUANTUM = Decimal("0.0001")


class InventoryError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def stock_on_hand(item, *, store=None, as_of=None) -> int:
    """
    How much of an item is held, computed from its movements.

    Written as two aggregates rather than one conditional expression, because
    the conditional form is easy to get subtly wrong and this is the number the
    whole module rests on.
    """
    movements = StockMovement.objects.filter(item=item)
    if store is not None:
        movements = movements.filter(store=store)
    if as_of is not None:
        movements = movements.filter(moved_on__lte=as_of)

    inbound = (
        movements.filter(kind__in=INBOUND_KINDS).aggregate(t=Sum("quantity"))["t"] or 0
    )
    outbound = (
        movements.exclude(kind__in=INBOUND_KINDS).aggregate(t=Sum("quantity"))["t"] or 0
    )
    return inbound - outbound


def available_from(item, *, store, day) -> int:
    """
    BR-INV-003. The most that can leave on `day` without the balance going
    below zero on that day or any day after it.

    Checking only today's balance let a backdated issue take stock that had not
    yet arrived on the date it was booked to, so the ledger showed a negative
    holding for the days in between.
    """
    balance = stock_on_hand(item, store=store, as_of=day)
    lowest = balance
    later = (
        StockMovement.objects.filter(item=item, store=store, moved_on__gt=day)
        .order_by("moved_on", "id")
        .values_list("moved_on", "kind", "quantity")
    )
    current_day = None
    for moved_on, kind, quantity in later:
        if current_day is not None and moved_on != current_day:
            lowest = min(lowest, balance)
        current_day = moved_on
        balance += quantity if kind in INBOUND_KINDS else -quantity
    return min(lowest, balance)


@transaction.atomic
def record_movement(
    *,
    item,
    store,
    kind,
    quantity,
    moved_on=None,
    supplier=None,
    unit_cost=None,
    reference="",
    note="",
    issue=None,
    user=None,
) -> StockMovement:
    """
    Record one stock movement.

    BR-INV-003 — an outbound movement that would take stock below zero is
    refused. Legacy had no such check, so `item_stock` could and did describe
    negative holdings.
    """
    if quantity is None or quantity <= 0:
        raise InventoryError(
            "quantity_not_positive", "A movement needs a quantity above zero."
        )
    if not item.is_active:
        raise InventoryError("item_inactive", f"{item.name} is not in use.")

    moved_on = moved_on or timezone.localdate()
    # BR-INV-008. Stock booked for a later date counted as held today.
    if moved_on > timezone.localdate():
        raise InventoryError(
            "in_the_future", "A stock movement cannot be dated in the future."
        )
    # BR-INV-009. A closed store can be emptied, but nothing new goes into it.
    if kind in INBOUND_KINDS and not store.is_active and issue is None:
        raise InventoryError("store_inactive", f"{store.name} is closed.")

    if kind not in INBOUND_KINDS:
        # Lock the item so two clerks cannot both take the last of it.
        locked = Item.objects.select_for_update().get(pk=item.pk)
        available = available_from(locked, store=store, day=moved_on)
        if quantity > available:
            raise InventoryError(
                "insufficient_stock",
                f"Only {available} of {locked.name} in {store.name}; "
                f"{quantity} requested.",
            )
        item = locked

    return StockMovement.objects.create(
        item=item,
        store=store,
        kind=kind,
        quantity=quantity,
        moved_on=moved_on,
        supplier=supplier,
        unit_cost=_q(unit_cost if unit_cost is not None else item.unit_cost),
        reference=reference,
        note=note,
        issue=issue,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def receive_stock(
    *, item, store, quantity, supplier=None, unit_cost=None, moved_on=None,
    reference="", note="", user=None,
) -> StockMovement:
    """Take delivery."""
    return record_movement(
        item=item,
        store=store,
        kind=MovementKind.RECEIPT,
        quantity=quantity,
        moved_on=moved_on,
        supplier=supplier,
        unit_cost=unit_cost,
        reference=reference,
        note=note,
        user=user,
    )


@transaction.atomic
def issue_item(
    *, item, store, issued_to, quantity, issued_on=None, due_on=None, note="",
    user=None,
) -> ItemIssue:
    """
    Hand stock to a person, and remove it from the store in the same
    transaction.

    BR-INV-007. Legacy wrote the issue row and left stock alone entirely — the
    `item_stock` ledger never learned that anything had gone out.
    """
    issued_on = issued_on or timezone.localdate()
    if not issued_to.is_active:
        raise InventoryError(
            "staff_inactive", f"{issued_to.full_name} is no longer on the staff."
        )
    if due_on is not None and due_on < issued_on:
        raise InventoryError(
            "due_before_issue", "An item cannot fall due before it is issued."
        )

    issue = ItemIssue.objects.create(
        item=item,
        store=store,
        issued_to=issued_to,
        quantity=quantity,
        issued_on=issued_on,
        due_on=due_on,
        note=note,
        issued_by=user,
        created_by=user,
        updated_by=user,
    )
    # Raises and rolls the issue back if there is not enough stock.
    record_movement(
        item=item,
        store=store,
        kind=MovementKind.ISSUE,
        quantity=quantity,
        moved_on=issued_on,
        reference=f"ISS-{issue.pk}",
        issue=issue,
        user=user,
    )
    return issue


@transaction.atomic
def return_item(*, issue, quantity=None, returned_on=None, note="", user=None) -> ItemIssue:
    """
    Take issued stock back, in whole or in part.

    ★ `returned_on` is written to its own field and `due_on` is untouched. There
    is no `is_returned` flag to invert: what is still out is
    `quantity - returned_quantity`.
    """
    # BR-INV-006. Work from the row as it stands now, locked: a second click on
    # Return (or a second clerk) holding an older copy brought the stock back
    # twice, since the constraint only bounds `returned_quantity`.
    issue = ItemIssue.objects.select_for_update().select_related("item", "store").get(
        pk=issue.pk
    )
    if not issue.is_outstanding:
        raise InventoryError(
            "already_returned", "Everything on that issue has already come back."
        )

    quantity = quantity if quantity is not None else issue.quantity_outstanding
    if quantity <= 0:
        raise InventoryError(
            "quantity_not_positive", "A return needs a quantity above zero."
        )
    # BR-INV-006
    if quantity > issue.quantity_outstanding:
        raise InventoryError(
            "exceeds_issued",
            f"Only {issue.quantity_outstanding} of that issue is still out.",
        )

    returned_on = returned_on or timezone.localdate()
    if returned_on < issue.issued_on:
        raise InventoryError(
            "returned_before_issue", "Stock cannot come back before it went out."
        )

    record_movement(
        item=issue.item,
        store=issue.store,
        kind=MovementKind.RETURN,
        quantity=quantity,
        moved_on=returned_on,
        reference=f"RET-{issue.pk}",
        issue=issue,
        user=user,
    )

    issue.returned_quantity += quantity
    # Only closed once everything is back — a partial return leaves it open.
    issue.returned_on = returned_on if not issue.is_outstanding else None
    issue.received_by = user
    issue.note = note or issue.note
    issue.updated_by = user
    issue.save(
        update_fields=[
            "returned_quantity", "returned_on", "received_by", "note",
            "updated_by", "updated_at",
        ]
    )
    return issue


@transaction.atomic
def adjust_stock(
    *, item, store, quantity, increase, reason, moved_on=None, user=None
) -> StockMovement:
    """
    Correct the book figure after a count.

    A reason is required: an unexplained adjustment is indistinguishable from a
    loss, and legacy allowed either direction with nothing recorded but a symbol.
    """
    if not reason.strip():
        raise InventoryError(
            "reason_required", "An adjustment needs a reason."
        )
    return record_movement(
        item=item,
        store=store,
        kind=MovementKind.ADJUSTMENT_IN if increase else MovementKind.ADJUSTMENT_OUT,
        quantity=quantity,
        moved_on=moved_on,
        note=reason,
        user=user,
    )


@transaction.atomic
def transfer_stock(
    *, item, from_store, to_store, quantity, moved_on=None, note="", user=None
) -> dict:
    """
    Move stock between stores as a matched pair, so the total never changes.
    """
    if from_store.pk == to_store.pk:
        raise InventoryError(
            "same_store", "The source and destination stores are the same."
        )

    out = record_movement(
        item=item, store=from_store, kind=MovementKind.TRANSFER_OUT,
        quantity=quantity, moved_on=moved_on, note=note, user=user,
    )
    into = record_movement(
        item=item, store=to_store, kind=MovementKind.TRANSFER_IN,
        quantity=quantity, moved_on=moved_on or out.moved_on, note=note, user=user,
    )
    return {"out": out, "in": into}


# ------------------------------------------------------------------- reports


def stock_report(*, store=None, category=None, low_only=False, as_of=None):
    """
    What is held, and what it is worth.

    Legacy had **no cost on a stock movement at all**, so inventory could not be
    valued — a school could not say what its storerooms were worth.
    """
    items = Item.objects.filter(is_active=True).select_related("category")
    if category is not None:
        items = items.filter(category=category)

    rows = []
    total_value = ZERO
    for item in items.order_by("code"):
        on_hand = stock_on_hand(item, store=store, as_of=as_of)
        if low_only and on_hand > item.reorder_level:
            continue
        value = _q(item.unit_cost * on_hand)
        rows.append(
            {
                "item": item.pk,
                "code": item.code,
                "name": item.name,
                "category": item.category.name,
                "unit": item.unit,
                "on_hand": on_hand,
                "reorder_level": item.reorder_level,
                "below_reorder": on_hand <= item.reorder_level,
                "unit_cost": item.unit_cost,
                "value": value,
            }
        )
        total_value += value

    return {
        "as_of": as_of,
        "store": store.pk if store else None,
        "rows": rows,
        "total_items": len(rows),
        "total_value": total_value,
    }


def movement_ledger(*, item, store=None, date_from=None, date_to=None):
    """
    Every movement of one item, with a running balance.

    The running figure is computed here, never stored — the same rule the
    general ledger follows.
    """
    movements = StockMovement.objects.filter(item=item).select_related(
        "store", "supplier"
    )
    if store is not None:
        movements = movements.filter(store=store)

    opening = 0
    if date_from:
        # Whatever was held the day before the window opens.
        opening = stock_on_hand(
            item, store=store, as_of=date_from - timedelta(days=1)
        )
        movements = movements.filter(moved_on__gte=date_from)
    if date_to:
        movements = movements.filter(moved_on__lte=date_to)

    running = opening
    rows = []
    for movement in movements.order_by("moved_on", "id"):
        running += movement.signed_quantity
        rows.append(
            {
                "movement": movement.pk,
                "date": movement.moved_on,
                "kind": movement.kind,
                "kind_display": movement.get_kind_display(),
                "store": movement.store.name,
                "quantity": movement.signed_quantity,
                "reference": movement.reference,
                "note": movement.note,
                "balance": running,
            }
        )

    return {
        "item": {"id": item.pk, "code": item.code, "name": item.name},
        "date_from": date_from,
        "date_to": date_to,
        "opening": opening,
        "rows": rows,
        "closing": running,
    }


def outstanding_issues(*, as_of=None):
    """
    What is still out with whom.

    ★ The report legacy could not produce: its `is_returned` flag was inverted
    at both ends, so the question had no reliable answer.
    """
    as_of = as_of or timezone.localdate()
    issues = (
        ItemIssue.objects.select_related("item", "store", "issued_to")
        .exclude(returned_quantity__gte=F("quantity"))
        .order_by("due_on", "issued_on")
    )

    rows = []
    for issue in issues:
        rows.append(
            {
                "issue": issue.pk,
                "item": issue.item.name,
                "code": issue.item.code,
                "store": issue.store.name,
                "issued_to": issue.issued_to.full_name,
                "issued_on": issue.issued_on,
                "due_on": issue.due_on,
                "quantity": issue.quantity,
                "returned": issue.returned_quantity,
                "outstanding": issue.quantity_outstanding,
                "days_overdue": issue.days_overdue(as_of=as_of),
            }
        )
    return {"as_of": as_of, "rows": rows, "total_outstanding": len(rows)}
