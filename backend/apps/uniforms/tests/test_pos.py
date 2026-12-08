"""
The uniform shop's arithmetic.

The first three tests are the ones this module exists for: legacy's change was
the unit price minus a literal zero, its total was never computed, and its
payment method was hardcoded to 0.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.core.fields import ZERO
from apps.uniforms.models import SaleStatus, UniformSale
from apps.uniforms.services import catalogue_service, pos_service
from apps.uniforms.services.catalogue_service import CatalogueError
from apps.uniforms.services.pos_service import UniformError

pytestmark = pytest.mark.django_db


def _sale(shop, learner=None, customer_name="Walk-in"):
    return pos_service.start_sale(
        store=shop,
        learner=learner,
        customer_name="" if learner else customer_name,
        sold_on=date(2026, 3, 2),
    )


# ------------------------------------------------------ ★ the money defects


def test_change_is_tendered_less_total(stocked_shirt_m, shop, chart, period):
    """
    ★ **The defect this module exists to fix.**

        $customer_change = $sellingprice - 0;

    Legacy's change was the selling price of **one** shirt — $12.50 — whatever
    the customer bought and whatever they handed over. Buy four at $12.50 and
    pay with $60, and the change is $10.00.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("60.00"))

    assert sale.total == Decimal("50.0000")
    assert sale.change_due == Decimal("10.0000")
    # Not the unit price, which is what legacy stored.
    assert sale.change_due != stocked_shirt_m.selling_price


def test_the_total_is_quantity_times_price(stocked_shirt_m, shop, chart, period):
    """
    ★ Legacy stored `'amount' => $amountpaid` — whatever the form posted.
    `quantity × sellingprice` happened nowhere in the POS.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=3)
    sale.refresh_from_db()

    assert sale.subtotal == Decimal("37.5000")
    assert sale.total == Decimal("37.5000")
    assert sale.lines.get().line_total == Decimal("37.5000")


def test_the_payment_method_is_recorded(stocked_shirt_m, shop, chart, period):
    """★ Legacy hardcoded `'payment' => 0` despite loading a method picker."""
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(
        sale=sale, amount_tendered=Decimal("20.00"), payment_method="bank"
    )

    assert sale.payment_method == "bank"


# -------------------------------------------------------------- line totals


def test_a_discount_comes_off_the_line():
    result = pos_service.compute_line(
        quantity=4, unit_price=Decimal("12.50"), discount_amount=Decimal("5.00")
    )
    assert result["line_total"] == Decimal("45.0000")


def test_a_discount_cannot_exceed_the_line():
    with pytest.raises(UniformError) as exc:
        pos_service.compute_line(
            quantity=1, unit_price=Decimal("12.50"), discount_amount=Decimal("20.00")
        )
    assert exc.value.code == "discount_exceeds_line"


def test_a_line_needs_a_quantity():
    with pytest.raises(UniformError) as exc:
        pos_service.compute_line(quantity=0, unit_price=Decimal("12.50"))
    assert exc.value.code == "quantity_not_positive"


def test_the_sale_total_is_the_sum_of_its_lines(
    stocked_shirt_m, stocked_shirt_l, shop, chart, period
):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    pos_service.add_line(
        sale=sale, variant=stocked_shirt_l, quantity=1, discount_amount=Decimal("1.00")
    )
    sale.refresh_from_db()

    assert sale.subtotal == Decimal("39.0000")  # 25.00 + 14.00
    assert sale.discount_total == Decimal("1.0000")
    assert sale.total == Decimal("38.0000")


# ------------------------------------------------------------------- stock


def test_a_sale_cannot_exceed_the_stock(stocked_shirt_m, shop):
    """
    ★ `$leftquantity = $quantity2 - $quantityuser;` was written straight back,
    with no guard: selling 60 of 50 stored −10.
    """
    sale = _sale(shop)
    with pytest.raises(UniformError) as exc:
        pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=60)
    assert exc.value.code == "insufficient_stock"


def test_lines_accumulate_against_the_same_stock(stocked_shirt_m, shop):
    """Two lines of the same shirt cannot together exceed what is held."""
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=30)
    with pytest.raises(UniformError) as exc:
        pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=30)
    assert exc.value.code == "insufficient_stock"


def test_completing_moves_the_stock(stocked_shirt_m, shop, chart, period):
    """★ Legacy's POS and the stock ledger were two unguarded statements."""
    from apps.inventory.services import stock_service

    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 50

    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=5)
    # Nothing has moved while the sale is still a draft.
    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 50

    pos_service.complete_sale(sale=sale, amount_tendered=Decimal("100.00"))
    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 45


def test_a_sale_of_an_inactive_variant_is_refused(stocked_shirt_m, shop):
    catalogue_service.deactivate_variant(variant=stocked_shirt_m)
    sale = _sale(shop)
    with pytest.raises(UniformError) as exc:
        pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    assert exc.value.code == "variant_inactive"


# --------------------------------------------------------------- the sale


def test_a_sale_needs_a_customer(shop):
    with pytest.raises(UniformError) as exc:
        pos_service.start_sale(store=shop, customer_name="   ")
    assert exc.value.code == "no_customer"


def test_an_empty_sale_cannot_be_completed(shop, chart, period):
    sale = _sale(shop)
    with pytest.raises(UniformError) as exc:
        pos_service.complete_sale(sale=sale, amount_tendered=Decimal("10.00"))
    assert exc.value.code == "sale_is_empty"


def test_short_payment_is_refused(stocked_shirt_m, shop, chart, period):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    with pytest.raises(UniformError) as exc:
        pos_service.complete_sale(sale=sale, amount_tendered=Decimal("30.00"))
    assert exc.value.code == "insufficient_tender"


def test_a_completed_sale_cannot_be_added_to(stocked_shirt_m, shop, chart, period):
    """BR-UNI-006 — a completed sale is voided, not edited."""
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("12.50"))

    with pytest.raises(UniformError) as exc:
        pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    assert exc.value.code == "sale_not_draft"


def test_a_line_can_be_taken_out_of_a_draft(
    stocked_shirt_m, stocked_shirt_l, shop, chart, period
):
    sale = _sale(shop)
    line = pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    pos_service.add_line(sale=sale, variant=stocked_shirt_l, quantity=1)
    pos_service.remove_line(sale=sale, line_id=line.pk)
    sale.refresh_from_db()

    assert sale.total == Decimal("14.0000")


# ---------------------------------------------------------------- on account


def test_a_learner_can_buy_on_account(stocked_shirt_m, shop, learner, chart, period):
    """
    BR-UNI-007. Legacy had no notion of an unpaid sale: `amount` was whatever
    was posted and `balance` was the unit price.
    """
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    sale = pos_service.complete_sale(
        sale=sale, amount_tendered=Decimal("20.00"), on_account=True
    )

    assert sale.total == Decimal("50.0000")
    assert sale.amount_paid == Decimal("20.0000")
    assert sale.balance == Decimal("30.0000")


def test_a_walk_in_cannot_buy_on_account(stocked_shirt_m, shop, chart, period):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    with pytest.raises(UniformError) as exc:
        pos_service.complete_sale(sale=sale, on_account=True)
    assert exc.value.code == "no_account"


# ------------------------------------------------------------------ voiding


def test_voiding_puts_the_stock_back(stocked_shirt_m, shop, learner, chart, period):
    from apps.inventory.services import stock_service

    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=5)
    sale = pos_service.complete_sale(
        sale=sale, amount_tendered=ZERO, on_account=True
    )
    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 45

    pos_service.void_sale(sale=sale, reason="Wrong size")
    sale.refresh_from_db()

    assert sale.status == SaleStatus.VOIDED
    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 50


def test_voiding_reverses_the_ledger(stocked_shirt_m, shop, learner, chart, period):
    from apps.finance.services import ledger_service

    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    before = ledger_service.account_balance(chart["4100"])["balance"]
    pos_service.void_sale(sale=sale)
    after = ledger_service.account_balance(chart["4100"])["balance"]

    assert after == ZERO
    assert before == Decimal("25.0000")


def test_a_paid_sale_cannot_be_voided(stocked_shirt_m, shop, learner, chart, period):
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("12.50"))

    with pytest.raises(UniformError) as exc:
        pos_service.void_sale(sale=sale)
    assert exc.value.code == "sale_has_payments"


def test_a_draft_is_discarded_not_voided(stocked_shirt_m, shop):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    with pytest.raises(UniformError) as exc:
        pos_service.void_sale(sale=sale)
    assert exc.value.code == "sale_is_draft"


# ------------------------------------------------------------ the GL posting


def test_a_cash_sale_posts_revenue_and_cost(stocked_shirt_m, shop, chart, period):
    """
    BR-UNI-008.

        Dr Cash 25.00 / Cr Uniform sales 25.00
        Dr Cost of uniforms 16.00 / Cr Inventory 16.00

    Legacy posted nothing at all: the uniform shop's takings never reached the
    ledger, and no sale line carried a cost, so its margin was unknowable.
    """
    from apps.finance.services import ledger_service

    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("25.00"))

    assert sale.journal_entry is not None
    assert ledger_service.account_balance(chart["1000"])["balance"] == Decimal("25.0000")
    assert ledger_service.account_balance(chart["4100"])["balance"] == Decimal("25.0000")
    assert ledger_service.account_balance(chart["5000"])["balance"] == Decimal("16.0000")
    assert ledger_service.account_balance(chart["1300"])["balance"] == Decimal("-16.0000")


def test_a_sale_on_account_posts_to_receivables(
    stocked_shirt_m, shop, learner, chart, period
):
    from apps.finance.services import ledger_service

    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    assert ledger_service.account_balance(chart["1200"])["balance"] == Decimal("25.0000")
    assert ledger_service.account_balance(chart["1000"])["balance"] == ZERO


def test_the_posting_balances(stocked_shirt_m, shop, chart, period):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=3)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("40.00"))

    lines = sale.journal_entry.lines.all()
    assert sum(line.debit for line in lines) == sum(line.credit for line in lines)


# --------------------------------------------------------------- receipting


def test_a_payment_settles_a_sale(stocked_shirt_m, shop, learner, chart, period):
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    pos_service.receive_payment(
        learner=learner,
        amount=Decimal("30.00"),
        received_on=date(2026, 3, 10),
        allocations=[{"sale": sale.pk, "amount": Decimal("30.00")}],
    )
    sale.refresh_from_db()

    assert sale.amount_paid == Decimal("30.0000")
    assert sale.balance == Decimal("20.0000")


def test_an_allocation_cannot_exceed_the_sale(
    stocked_shirt_m, shop, learner, chart, period
):
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    with pytest.raises(UniformError) as exc:
        pos_service.receive_payment(
            learner=learner,
            amount=Decimal("50.00"),
            allocations=[{"sale": sale.pk, "amount": Decimal("50.00")}],
        )
    assert exc.value.code == "exceeds_sale_balance"


def test_an_allocation_cannot_exceed_the_payment(
    stocked_shirt_m, stocked_shirt_l, shop, learner, chart, period
):
    sale_a = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale_a, variant=stocked_shirt_m, quantity=2)
    sale_a = pos_service.complete_sale(sale=sale_a, amount_tendered=ZERO, on_account=True)

    sale_b = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale_b, variant=stocked_shirt_l, quantity=2)
    sale_b = pos_service.complete_sale(sale=sale_b, amount_tendered=ZERO, on_account=True)

    with pytest.raises(UniformError) as exc:
        pos_service.receive_payment(
            learner=learner,
            amount=Decimal("30.00"),
            allocations=[
                {"sale": sale_a.pk, "amount": Decimal("25.00")},
                {"sale": sale_b.pk, "amount": Decimal("25.00")},
            ],
        )
    assert exc.value.code == "exceeds_payment"


def test_a_payment_cannot_cross_learners(
    stocked_shirt_m, shop, learner, chart, period
):
    from apps.learners.models import Learner

    other = Learner.objects.create(
        admission_no="ADM00098", first_name="Tapiwa", last_name="Ncube", gender="male"
    )
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    with pytest.raises(UniformError) as exc:
        pos_service.receive_payment(
            learner=other,
            amount=Decimal("12.50"),
            allocations=[{"sale": sale.pk, "amount": Decimal("12.50")}],
        )
    assert exc.value.code == "learner_mismatch"


def test_a_payment_posts_to_the_ledger(learner, chart, period):
    from apps.finance.services import ledger_service

    pos_service.receive_payment(
        learner=learner, amount=Decimal("40.00"), received_on=date(2026, 3, 10)
    )
    assert ledger_service.account_balance(chart["1000"])["balance"] == Decimal("40.0000")
    assert ledger_service.account_balance(chart["1200"])["balance"] == Decimal("-40.0000")


def test_a_payment_must_be_positive(learner, chart, period):
    with pytest.raises(UniformError) as exc:
        pos_service.receive_payment(learner=learner, amount=ZERO)
    assert exc.value.code == "amount_not_positive"


# ---------------------------------------------------------------- statement


def test_the_statement_runs_a_balance(stocked_shirt_m, shop, learner, chart, period):
    """
    Legacy's `uniformstatement` stored the running balance as `decimal(10,0)` —
    a statement that could not express cents.
    """
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=3)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    pos_service.receive_payment(
        learner=learner,
        amount=Decimal("20.50"),
        received_on=date(2026, 3, 10),
        allocations=[{"sale": sale.pk, "amount": Decimal("20.50")}],
    )

    result = pos_service.statement(learner=learner)
    assert [row["kind"] for row in result["rows"]] == ["sale", "payment"]
    assert result["rows"][0]["balance"] == Decimal("37.5000")
    assert result["closing_balance"] == Decimal("17.0000")


def test_a_voided_sale_leaves_the_statement(
    stocked_shirt_m, shop, learner, chart, period
):
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)
    pos_service.void_sale(sale=sale)

    result = pos_service.statement(learner=learner)
    assert result["rows"] == []
    assert result["closing_balance"] == ZERO


# ------------------------------------------------------------ sales report


def test_the_sales_report_shows_the_margin(stocked_shirt_m, shop, chart, period):
    """★ The report legacy could not produce: no sale line carried a cost."""
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    pos_service.complete_sale(sale=sale, amount_tendered=Decimal("50.00"))

    result = pos_service.sales_report()
    assert result["total_revenue"] == Decimal("50.0000")
    assert result["total_cost"] == Decimal("32.0000")
    assert result["total_margin"] == Decimal("18.0000")
    assert result["rows"][0]["units"] == 4


def test_a_draft_is_not_in_the_sales_report(stocked_shirt_m, shop):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    assert pos_service.sales_report()["rows"] == []


# ----------------------------------------------------------- the catalogue


def test_a_variant_gets_its_own_stock_item(shirt_m):
    """
    ★ BR-UNI-009. Legacy kept `quantity varchar(200)` on the catalogue row — a
    parallel stock system `item_stock` knew nothing about.
    """
    assert shirt_m.item_id is not None
    assert shirt_m.item.code == "SHIRT-M-WHITE"
    assert shirt_m.item.unit_cost == Decimal("8.0000")


def test_a_duplicate_variant_is_refused(shirt, shirt_m):
    with pytest.raises(CatalogueError) as exc:
        catalogue_service.create_variant(
            product=shirt, size="M", colour="White", selling_price=Decimal("13.00")
        )
    assert exc.value.code == "variant_exists"


def test_repricing_leaves_past_sales_alone(stocked_shirt_m, shop, chart, period):
    """
    Legacy read the current `sellingprice` whenever it rendered a past sale, so
    a price change silently restated history.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("25.00"))

    catalogue_service.set_price(variant=stocked_shirt_m, selling_price=Decimal("20.00"))
    sale.refresh_from_db()

    assert sale.total == Decimal("25.0000")
    assert sale.lines.get().unit_price == Decimal("12.5000")


def test_cost_lives_on_the_stock_item(shirt_m):
    catalogue_service.set_cost(variant=shirt_m, unit_cost=Decimal("9.25"))
    shirt_m.item.refresh_from_db()
    assert shirt_m.item.unit_cost == Decimal("9.2500")


def test_deactivating_keeps_the_history(stocked_shirt_m, shop, chart, period):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    pos_service.complete_sale(sale=sale, amount_tendered=Decimal("12.50"))

    catalogue_service.deactivate_variant(variant=stocked_shirt_m)
    sale.refresh_from_db()

    assert sale.lines.get().variant_id == stocked_shirt_m.pk


def test_a_variant_in_an_open_sale_cannot_be_retired(stocked_shirt_m, shop):
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    with pytest.raises(CatalogueError) as exc:
        catalogue_service.deactivate_variant(variant=stocked_shirt_m)
    assert exc.value.code == "variant_in_draft_sale"


# --------------------------------------------------------------- stock levels


def test_stock_levels_read_the_real_ledger(stocked_shirt_m, stocked_shirt_l, shop):
    """
    ★ Legacy's `Unifstocklevel` read a `varchar(200)` on the catalogue row that
    only the uniform module ever wrote to.
    """
    result = catalogue_service.stock_levels(store=shop)
    by_code = {row["code"]: row for row in result["rows"]}

    assert by_code["SHIRT-M-WHITE"]["on_hand"] == 50
    assert by_code["SHIRT-M-WHITE"]["value_at_cost"] == Decimal("400.0000")
    assert by_code["SHIRT-M-WHITE"]["value_at_retail"] == Decimal("625.0000")
    assert result["total_at_cost"] == Decimal("580.0000")  # 400 + 180


def test_low_stock_is_flagged(stocked_shirt_m, shop, chart, period):
    """Legacy had no reorder level, so running out was found at the shelf."""
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=47)
    pos_service.complete_sale(sale=sale, amount_tendered=Decimal("600.00"))

    result = catalogue_service.stock_levels(store=shop, low_only=True)
    assert [row["code"] for row in result["rows"]] == ["SHIRT-M-WHITE"]
    assert result["rows"][0]["below_reorder"] is True


# --------------------------------------------------------------- numbering


def test_sales_and_payments_have_separate_series(
    stocked_shirt_m, shop, learner, chart, period
):
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)
    payment = pos_service.receive_payment(learner=learner, amount=Decimal("5.00"))

    assert sale.number.startswith("UNI")
    assert payment.number.startswith("UPY")


def test_the_draft_belongs_to_whoever_started_it(shop, admin_client):
    """
    BR-FIN-005. Legacy's `uniformpostemp` was global and unowned, so two
    cashiers serving at once interleaved their baskets — and committing a draft
    lost the `discount` and `cost` columns `uniformpos` did not have.
    """
    from apps.accounts.models import User

    user = User.objects.get(username="uni-adm")
    sale = pos_service.start_sale(store=shop, customer_name="Walk-in", user=user)

    assert sale.sold_by == user
    assert UniformSale.objects.get(pk=sale.pk).status == SaleStatus.DRAFT


# ------------------------------------------------------------------ the audit


def test_a_sale_is_completed_once(stocked_shirt_m, shop, learner, chart, period):
    """BR-UNI-009. Two clicks on Complete (or two tills) sell the stock once."""
    from apps.inventory.services import stock_service

    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=5)
    first = UniformSale.objects.get(pk=sale.pk)
    second = UniformSale.objects.get(pk=sale.pk)
    pos_service.complete_sale(sale=first, on_account=True)

    with pytest.raises(UniformError) as exc:
        pos_service.complete_sale(sale=second, on_account=True)
    assert exc.value.code == "sale_not_draft"
    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 45


def test_a_sale_is_voided_once(stocked_shirt_m, shop, learner, chart, period):
    """BR-UNI-009. A second void from an older copy changes nothing."""
    from apps.inventory.services import stock_service

    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=5)
    pos_service.complete_sale(sale=sale, on_account=True)
    first = UniformSale.objects.get(pk=sale.pk)
    second = UniformSale.objects.get(pk=sale.pk)
    pos_service.void_sale(sale=first)

    voided = pos_service.void_sale(sale=second)
    assert voided.status == SaleStatus.VOIDED
    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 50


def test_a_sale_is_dated_when_the_stock_was_there(
    stocked_shirt_m, shop, learner, chart, period
):
    """BR-UNI-004. Not before the stock arrived (5 January), and not in the future."""
    from datetime import timedelta

    from django.utils import timezone

    with pytest.raises(UniformError) as exc:
        pos_service.start_sale(
            store=shop, learner=learner,
            sold_on=timezone.localdate() + timedelta(days=30),
        )
    assert exc.value.code == "in_the_future"

    early = pos_service.start_sale(store=shop, learner=learner, sold_on=date(2026, 1, 2))
    with pytest.raises(UniformError) as exc:
        pos_service.add_line(sale=early, variant=stocked_shirt_m, quantity=1)
    assert exc.value.code == "insufficient_stock"


def test_a_statement_from_a_date_carries_what_was_owed(
    stocked_shirt_m, shop, learner, chart, period
):
    """BR-UNI-007. The closing balance is what the learner owes, whatever the window."""
    sale = pos_service.start_sale(store=shop, learner=learner, sold_on=date(2026, 2, 2))
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    sale = pos_service.complete_sale(sale=sale, on_account=True)

    result = pos_service.statement(learner=learner, date_from=date(2026, 3, 1))
    assert result["opening_balance"] == sale.total
    assert result["closing_balance"] == sale.total
