"""
Stock movements and issues.

The first tests are the ones that matter: legacy's issue flag was inverted at
both ends, and its stock direction was a character.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.inventory.models import ItemIssue, MovementKind, StockMovement
from apps.inventory.services import stock_service
from apps.inventory.services.stock_service import InventoryError

pytestmark = pytest.mark.django_db


# --------------------------------------------------------- ★ the issue flag


def test_an_issued_item_is_outstanding(stocked_projector, main_store, teacher):
    """
    ★ **The defect this module exists to fix.**

    `item_issue.is_returned int(2) NOT NULL DEFAULT '1'`, and `Issueitem::add()`
    never sets it — so **every item issued was born flagged as returned**.
    Nothing in the system could say what was actually out.
    """
    issue = stock_service.issue_item(
        item=stocked_projector,
        store=main_store,
        issued_to=teacher,
        quantity=1,
        issued_on=date(2026, 3, 5),
    )
    assert issue.is_outstanding
    assert issue.quantity_outstanding == 1
    assert issue.returned_on is None


def test_returning_marks_it_returned(stocked_projector, main_store, teacher):
    """
    ★ And the other end: `Issueitem::returnItem()` set `is_returned` to **0** —
    the value meaning *not* returned. The flag was inverted in both directions.
    """
    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher,
        quantity=1, issued_on=date(2026, 3, 5),
    )
    stock_service.return_item(issue=issue, returned_on=date(2026, 3, 10))
    issue.refresh_from_db()

    assert not issue.is_outstanding
    assert issue.returned_quantity == 1
    assert issue.returned_on == date(2026, 3, 10)


def test_there_is_no_is_returned_flag():
    """`returned_quantity < quantity` is the definition — nothing to invert."""
    field_names = {f.name for f in ItemIssue._meta.get_fields()}
    assert "is_returned" not in field_names


def test_a_partial_return_leaves_the_issue_open(stocked_chalk, main_store, teacher):
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher,
        quantity=10, issued_on=date(2026, 3, 5),
    )
    stock_service.return_item(issue=issue, quantity=4, returned_on=date(2026, 3, 10))
    issue.refresh_from_db()

    assert issue.is_outstanding
    assert issue.quantity_outstanding == 6
    assert issue.returned_on is None, "not closed until everything is back"


def test_more_cannot_come_back_than_went_out(stocked_chalk, main_store, teacher):
    """BR-INV-006."""
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher,
        quantity=5, issued_on=date(2026, 3, 5),
    )
    with pytest.raises(InventoryError) as exc:
        stock_service.return_item(issue=issue, quantity=6)
    assert exc.value.code == "exceeds_issued"


def test_the_due_date_survives_the_return(stocked_projector, main_store, teacher):
    """
    BR-INV-005. `returnItem()` overwrote `return_date`, which held the due date
    from the issue form — the same defect as the library.
    """
    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1,
        issued_on=date(2026, 3, 5), due_on=date(2026, 3, 12),
    )
    stock_service.return_item(issue=issue, returned_on=date(2026, 3, 20))
    issue.refresh_from_db()

    assert issue.due_on == date(2026, 3, 12)
    assert issue.returned_on == date(2026, 3, 20)


# ------------------------------------------------------ ★ the direction


def test_direction_comes_from_the_kind_not_a_character(stocked_chalk, main_store):
    """
    ★ **Deprecate** MKS. `item_stock.symbol varchar(10) DEFAULT '+'` — a stock
    movement's *direction* was a plus or minus sign stored as text, so a typo
    silently reversed a movement and stock on hand was only as reliable as that
    one character.
    """
    field_names = {f.name for f in StockMovement._meta.get_fields()}
    assert "symbol" not in field_names

    receipt = StockMovement.objects.filter(kind=MovementKind.RECEIPT).first()
    assert receipt.signed_quantity == 100

    issue = stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind=MovementKind.ISSUE, quantity=5
    )
    assert issue.signed_quantity == -5


def test_stock_on_hand_is_the_sum_of_movements(stocked_chalk, main_store):
    """BR-INV-002."""
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 100

    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind=MovementKind.ISSUE, quantity=30
    )
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 70

    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind=MovementKind.RETURN, quantity=10
    )
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 80


def test_stock_respects_an_as_of_date(chalk, main_store):
    stock_service.receive_stock(
        item=chalk, store=main_store, quantity=50, moved_on=date(2026, 1, 1)
    )
    stock_service.receive_stock(
        item=chalk, store=main_store, quantity=20, moved_on=date(2026, 6, 1)
    )
    assert stock_service.stock_on_hand(chalk, as_of=date(2026, 3, 1)) == 50
    assert stock_service.stock_on_hand(chalk) == 70


def test_stock_cannot_go_negative(stocked_chalk, main_store):
    """
    BR-INV-003. Legacy had no such check, so `item_stock` could describe
    negative holdings.
    """
    with pytest.raises(InventoryError) as exc:
        stock_service.record_movement(
            item=stocked_chalk, store=main_store, kind=MovementKind.ISSUE, quantity=101
        )
    assert exc.value.code == "insufficient_stock"


def test_stock_is_counted_per_store(chalk, main_store, annex):
    stock_service.receive_stock(item=chalk, store=main_store, quantity=40)
    stock_service.receive_stock(item=chalk, store=annex, quantity=10)

    assert stock_service.stock_on_hand(chalk, store=main_store) == 40
    assert stock_service.stock_on_hand(chalk, store=annex) == 10
    assert stock_service.stock_on_hand(chalk) == 50


# ------------------------------------------------------------------ issuing


def test_issuing_removes_the_stock(stocked_chalk, main_store, teacher):
    """
    BR-INV-007. Legacy wrote the issue row and left `item_stock` alone entirely
    — the stock ledger never learned that anything had gone out.
    """
    stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=25
    )
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 75


def test_returning_puts_the_stock_back(stocked_chalk, main_store, teacher):
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=25
    )
    stock_service.return_item(issue=issue, quantity=25)
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 100


def test_issuing_more_than_is_held_is_refused(stocked_chalk, main_store, teacher):
    with pytest.raises(InventoryError) as exc:
        stock_service.issue_item(
            item=stocked_chalk, store=main_store, issued_to=teacher, quantity=200
        )
    assert exc.value.code == "insufficient_stock"


def test_a_failed_issue_leaves_no_issue_row(stocked_chalk, main_store, teacher):
    """The issue and its movement are written together or not at all."""
    with pytest.raises(InventoryError):
        stock_service.issue_item(
            item=stocked_chalk, store=main_store, issued_to=teacher, quantity=200
        )
    assert not ItemIssue.objects.exists()


def test_a_due_date_before_the_issue_is_refused(stocked_chalk, main_store, teacher):
    with pytest.raises(InventoryError) as exc:
        stock_service.issue_item(
            item=stocked_chalk, store=main_store, issued_to=teacher, quantity=1,
            issued_on=date(2026, 3, 5), due_on=date(2026, 3, 1),
        )
    assert exc.value.code == "due_before_issue"


def test_a_consumable_needs_no_due_date(stocked_chalk, main_store, teacher):
    issue = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=5
    )
    assert issue.due_on is None
    assert issue.days_overdue() == 0


def test_overdue_is_counted_from_the_due_date(stocked_projector, main_store, teacher):
    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1,
        # After the projectors arrived (1 March): BR-INV-003 refuses an issue
        # dated before the stock was there.
        issued_on=date(2026, 3, 2), due_on=date(2026, 3, 9),
    )
    assert issue.days_overdue(as_of=date(2026, 3, 21)) == 12


# ------------------------------------------------------------- adjustments


def test_an_adjustment_needs_a_reason(stocked_chalk, main_store):
    """
    An unexplained adjustment is indistinguishable from a loss, and legacy
    allowed either direction with nothing recorded but a symbol.
    """
    with pytest.raises(InventoryError) as exc:
        stock_service.adjust_stock(
            item=stocked_chalk, store=main_store, quantity=5, increase=False, reason="  "
        )
    assert exc.value.code == "reason_required"


def test_an_adjustment_moves_the_figure(stocked_chalk, main_store):
    stock_service.adjust_stock(
        item=stocked_chalk, store=main_store, quantity=6, increase=False,
        reason="Stock count 2026-03",
    )
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 94


# --------------------------------------------------------------- transfers


def test_a_transfer_moves_stock_without_changing_the_total(
    stocked_chalk, main_store, annex
):
    stock_service.transfer_stock(
        item=stocked_chalk, from_store=main_store, to_store=annex, quantity=30
    )
    assert stock_service.stock_on_hand(stocked_chalk, store=main_store) == 70
    assert stock_service.stock_on_hand(stocked_chalk, store=annex) == 30
    assert stock_service.stock_on_hand(stocked_chalk) == 100


def test_a_transfer_to_the_same_store_is_refused(stocked_chalk, main_store):
    with pytest.raises(InventoryError) as exc:
        stock_service.transfer_stock(
            item=stocked_chalk, from_store=main_store, to_store=main_store, quantity=5
        )
    assert exc.value.code == "same_store"


def test_a_transfer_out_of_an_empty_store_is_refused(stocked_chalk, main_store, annex):
    with pytest.raises(InventoryError) as exc:
        stock_service.transfer_stock(
            item=stocked_chalk, from_store=annex, to_store=main_store, quantity=5
        )
    assert exc.value.code == "insufficient_stock"


# ------------------------------------------------------------------ reports


def test_the_stock_report_values_the_holding(stocked_chalk, main_store):
    """
    Legacy had **no cost on a stock movement at all**, so a school could not say
    what its storerooms were worth.
    """
    report = stock_service.stock_report()
    row = next(r for r in report["rows"] if r["code"] == "ITM0001")
    assert row["on_hand"] == 100
    assert row["value"] == Decimal("250.0000")
    assert report["total_value"] == Decimal("250.0000")


def test_the_reorder_report_flags_what_is_low(chalk, main_store):
    stock_service.receive_stock(item=chalk, store=main_store, quantity=8)
    report = stock_service.stock_report(low_only=True)
    row = next(r for r in report["rows"] if r["code"] == "ITM0001")
    assert row["below_reorder"] is True
    assert row["on_hand"] == 8 and row["reorder_level"] == 10


def test_the_movement_ledger_runs_a_balance(stocked_chalk, main_store):
    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind=MovementKind.ISSUE,
        quantity=30, moved_on=date(2026, 3, 5),
    )
    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind=MovementKind.RETURN,
        quantity=10, moved_on=date(2026, 3, 10),
    )
    ledger = stock_service.movement_ledger(item=stocked_chalk)
    assert [row["balance"] for row in ledger["rows"]] == [100, 70, 80]
    assert ledger["closing"] == 80


def test_the_ledger_carries_an_opening_balance(stocked_chalk, main_store):
    stock_service.record_movement(
        item=stocked_chalk, store=main_store, kind=MovementKind.ISSUE,
        quantity=20, moved_on=date(2026, 6, 1),
    )
    ledger = stock_service.movement_ledger(item=stocked_chalk, date_from=date(2026, 5, 1))
    assert ledger["opening"] == 100
    assert ledger["closing"] == 80
    assert len(ledger["rows"]) == 1


def test_outstanding_issues_lists_what_is_actually_out(
    stocked_chalk, stocked_projector, main_store, teacher
):
    """★ The report legacy could not produce, because its flag was inverted."""
    stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=1
    )
    closed = stock_service.issue_item(
        item=stocked_chalk, store=main_store, issued_to=teacher, quantity=5
    )
    stock_service.return_item(issue=closed)

    report = stock_service.outstanding_issues()
    assert report["total_outstanding"] == 1
    assert report["rows"][0]["item"] == "Projector"


# ------------------------------------------------------------------ the audit


def test_stock_cannot_go_negative_on_any_date(chalk, main_store, teacher):
    """BR-INV-003. Not now, and not on the day an issue is backdated to."""
    stock_service.receive_stock(
        item=chalk, store=main_store, quantity=10, moved_on=date(2026, 6, 1)
    )
    with pytest.raises(InventoryError) as exc:
        stock_service.issue_item(
            item=chalk, store=main_store, issued_to=teacher, quantity=10,
            issued_on=date(2026, 3, 1),
        )
    assert exc.value.code == "insufficient_stock"
    assert not ItemIssue.objects.exists()

    # On or after the day it arrived, the same issue is fine.
    stock_service.issue_item(
        item=chalk, store=main_store, issued_to=teacher, quantity=10,
        issued_on=date(2026, 6, 1),
    )


def test_a_movement_cannot_be_dated_in_the_future(chalk, main_store):
    """BR-INV-008. Stock that has not arrived cannot be counted or issued."""
    from datetime import timedelta

    from django.utils import timezone

    with pytest.raises(InventoryError) as exc:
        stock_service.receive_stock(
            item=chalk, store=main_store, quantity=10,
            moved_on=timezone.localdate() + timedelta(days=60),
        )
    assert exc.value.code == "in_the_future"


def test_a_stale_return_cannot_bring_stock_back_twice(
    stocked_projector, main_store, teacher
):
    """BR-INV-006. Two clicks on Return, or two clerks, return it once."""
    issue = stock_service.issue_item(
        item=stocked_projector, store=main_store, issued_to=teacher, quantity=2
    )
    first = ItemIssue.objects.get(pk=issue.pk)
    second = ItemIssue.objects.get(pk=issue.pk)
    stock_service.return_item(issue=first)

    with pytest.raises(InventoryError) as exc:
        stock_service.return_item(issue=second)
    assert exc.value.code == "already_returned"
    assert stock_service.stock_on_hand(stocked_projector, store=main_store) == 3


def test_stock_goes_only_to_current_staff_and_open_stores(
    stocked_chalk, main_store, teacher
):
    """BR-INV-009."""
    teacher.is_active = False
    teacher.save(update_fields=["is_active"])
    with pytest.raises(InventoryError) as exc:
        stock_service.issue_item(
            item=stocked_chalk, store=main_store, issued_to=teacher, quantity=1
        )
    assert exc.value.code == "staff_inactive"

    main_store.is_active = False
    main_store.save(update_fields=["is_active"])
    with pytest.raises(InventoryError) as exc:
        stock_service.receive_stock(item=stocked_chalk, store=main_store, quantity=1)
    assert exc.value.code == "store_inactive"
    # A closed store can still be emptied.
    stock_service.adjust_stock(
        item=stocked_chalk, store=main_store, quantity=100, increase=False,
        reason="Closing the store",
    )
