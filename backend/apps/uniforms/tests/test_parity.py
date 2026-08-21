"""
Functional parity — Uniforms.

Each test names the recorded decision — Preserve, Improve or Deprecate — rather
than replicating MKS's behaviour. The defining defect is a single line:

    $customer_change = $sellingprice - 0;
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection

from apps.core.fields import ZERO
from apps.uniforms.models import (
    UniformPayment,
    UniformSale,
    UniformSaleLine,
    UniformVariant,
)
from apps.uniforms.services import catalogue_service, pos_service

pytestmark = pytest.mark.django_db


def _sale(shop, learner=None):
    return pos_service.start_sale(
        store=shop,
        learner=learner,
        customer_name="" if learner else "Walk-in",
        sold_on=date(2026, 3, 2),
    )


# ------------------------------------------------------------- ★ the change


def test_parity_change_is_not_the_unit_price(stocked_shirt_m, shop, chart, period):
    """
    ★ **Deprecate** MKS.

    `Uniformpos::index()`:

        $customer_change = $sellingprice - 0;
        ...
        'balance' => $customer_change

    Every sale stored the selling price of **one** unit as its `balance`. It
    ignored the quantity, ignored what the customer handed over, and was neither
    change nor an outstanding balance.

    Here `change_due` is `tendered − total`, and `balance` is `total − paid`:
    two different questions with two different answers.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("60.00"))

    legacy_balance = stocked_shirt_m.selling_price - 0  # what MKS wrote
    assert legacy_balance == Decimal("12.5000")

    assert sale.change_due == Decimal("10.0000")
    assert sale.balance == ZERO
    assert sale.change_due != legacy_balance


def test_parity_the_total_is_computed(stocked_shirt_m, shop, chart, period):
    """
    ★ **Deprecate** MKS.

    `'amount' => $amountpaid` — the sale stored whatever the form posted, and
    `quantity × sellingprice` appeared nowhere in the POS. Five shirts were
    recorded at whatever figure was typed.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=5)
    sale.refresh_from_db()

    assert sale.total == Decimal("62.5000") == 5 * stocked_shirt_m.selling_price


def test_parity_the_payment_method_is_not_hardcoded(
    stocked_shirt_m, shop, chart, period
):
    """
    ★ **Deprecate** MKS. `'payment' => 0` was hardcoded in `Uniformpos::index()`
    despite the form loading a payment-method picker and `add()` reading
    `post('payment')`.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    sale = pos_service.complete_sale(
        sale=sale, amount_tendered=Decimal("12.50"), payment_method="ecocash"
    )
    assert sale.payment_method == "ecocash"


# ------------------------------------------------------------------- money


def test_parity_money_has_four_decimal_places():
    """
    **Deprecate** MKS. `uniformstatement.debit`, `.credit` and `.balance` were
    `decimal(10,0)`; `unifreceipting.amount` was `decimal(11,0)` and
    `.total_amount` `decimal(10,0)` — **no cents anywhere on the statement**.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, numeric_scale
            FROM information_schema.columns
            WHERE table_name IN (
                'uniforms_uniformsale', 'uniforms_uniformsaleline',
                'uniforms_uniformpayment', 'uniforms_saleallocation',
                'uniforms_uniformvariant'
            )
            AND data_type = 'numeric'
            """
        )
        rows = cursor.fetchall()

    assert rows, "expected money columns"
    for table, column, scale in rows:
        assert scale == 4, f"{table}.{column} has scale {scale}"


def test_parity_money_is_not_a_varchar():
    """
    **Deprecate** MKS. `uniformitem.costprice`, `.sellingprice` and `.quantity`
    were `varchar(200)`; `uniformpos.amount` and `.balance` were `varchar(255)`.
    A price could be "12.50 each" and nothing would object.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'uniforms_%'
            AND column_name IN (
                'selling_price', 'unit_price', 'unit_cost', 'total', 'subtotal',
                'amount', 'amount_paid', 'amount_tendered', 'line_total',
                'discount_amount', 'discount_total'
            )
            """
        )
        for table, column, data_type in cursor.fetchall():
            assert data_type == "numeric", f"{table}.{column} is {data_type}"


def test_parity_money_is_not_an_integer():
    """
    **Deprecate** MKS. `uniformposrec.amount`, `.balance`, `.total_amount` and
    `.discount` are all `int(25)`, and `unif_stock_mgnt.profit_loss` is
    `int(255)`. Between `varchar`, `decimal(10,0)` and `int`, the module stored
    money three different ways and none of them could hold a cent.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'uniforms_%'
            AND column_name IN ('discount_amount', 'discount_total', 'balance',
                                'amount', 'total', 'total_amount')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        assert data_type == "numeric", f"{table}.{column} is {data_type}"


def test_parity_the_draft_and_the_real_thing_agree(stocked_shirt_m, shop, chart, period):
    """
    **Deprecate** MKS. `uniformpostemp` carried `discount` and `cost` columns
    that `uniformpos` did not, so committing a draft **lost both**, and
    `unifreceipttemp.total_amount int(11)` typed the same field differently from
    `unifreceipting.total_amount decimal(10,0)`.

    A draft here is the same row as the completed sale, so nothing can be lost
    in the crossing.
    """
    sale = _sale(shop)
    pos_service.add_line(
        sale=sale, variant=stocked_shirt_m, quantity=2, discount_amount=Decimal("3.00")
    )
    draft_id = sale.pk
    line = sale.lines.get()
    assert line.discount_amount == Decimal("3.0000")
    assert line.unit_cost == Decimal("8.0000")

    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("25.00"))
    assert sale.pk == draft_id

    line.refresh_from_db()
    assert line.discount_amount == Decimal("3.0000"), "the discount survived"
    assert line.unit_cost == Decimal("8.0000"), "the cost survived"


# ------------------------------------------------------------------- stock


def test_parity_stock_cannot_go_negative(stocked_shirt_m, shop):
    """
    ★ **Deprecate** MKS.

        $leftquantity = $quantity2 - $quantityuser;

    …written straight back with no guard. Selling 60 of 50 stored −10, in a
    `varchar(200)`.
    """
    from apps.inventory.services import stock_service
    from apps.uniforms.services.pos_service import UniformError

    sale = _sale(shop)
    with pytest.raises(UniformError):
        pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=60)

    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 50


def test_parity_there_is_one_stock_system(shirt_m):
    """
    ★ **Improve** MKS. `uniformitem` carried its own `quantity` and
    `originalqnty` as `varchar(200)` — a second stock system `item_stock` knew
    nothing about, with no cost, no movement history and no valuation.

    A variant has no quantity of its own: it points at an `inventory.Item`.
    """
    field_names = {f.name for f in UniformVariant._meta.get_fields()}
    assert "quantity" not in field_names
    assert "originalqnty" not in field_names
    assert shirt_m.item_id is not None


def test_parity_a_movement_is_written_once(stocked_shirt_m, shop, chart, period):
    """
    ★ **Deprecate** MKS.

    `unif_stock_mvmnt` holds every outbound movement **twice** — the same sale,
    the same quantity, differing only in how `balance varchar(255)` was
    formatted:

        (3, '2025-01-04', 'YT28', ..., 57, '-38.00'),
        (4, '2025-01-04', 'YT28', ..., 57, '-38'),

    The one inbound row in the live data is written once, so the duplication
    struck sales alone and every sold item was counted out of stock twice.
    """
    from apps.inventory.models import MovementKind, StockMovement

    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=6)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("80.00"))

    movements = StockMovement.objects.filter(
        reference=sale.number, kind=MovementKind.ISSUE
    )
    assert movements.count() == 1, "one line, one movement"
    assert movements.get().quantity == 6


def test_parity_on_hand_is_derived_not_stored(stocked_shirt_m, shop, chart, period):
    """
    ★ **Deprecate** MKS. `unif_stock_level.qnty_on_hand` was a denormalised
    `int` that nothing forced to agree with `unif_stock_mvmnt` — and **19 rows
    of the live table are negative**, down to `-85`.

    On hand is summed from the movements, so there is no second figure to drift.
    """
    from apps.inventory.services import stock_service

    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=8)
    pos_service.complete_sale(sale=sale, amount_tendered=Decimal("100.00"))

    assert stock_service.stock_on_hand(stocked_shirt_m.item, store=shop) == 42

    variant_fields = {f.name for f in UniformVariant._meta.get_fields()}
    assert "qnty_on_hand" not in variant_fields
    assert "on_hand" not in variant_fields


def test_parity_the_sale_and_the_stock_move_together(
    stocked_shirt_m, shop, chart, period
):
    """
    ★ **Deprecate** MKS. `add()` and `updateQnty()` were two unguarded
    statements: a failure between them left a sale with no stock movement, or
    stock relieved with no sale.
    """
    from apps.inventory.models import MovementKind, StockMovement

    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=3)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("40.00"))

    movement = StockMovement.objects.get(reference=sale.number)
    assert movement.kind == MovementKind.ISSUE
    assert movement.quantity == 3


# ------------------------------------------------------------------ schema


def test_parity_attributes_are_fields_not_eav(shirt_m):
    """
    **Deprecate** MKS. `uniformitem` had six `varchar` group/value pairs —
    `group1`/`value1` through `group3`/`value3` plus a gender pair — a
    hand-rolled EAV for size, style, colour and gender that no query could
    filter on reliably.
    """
    field_names = {f.name for f in UniformVariant._meta.get_fields()}
    for name in ("size", "colour", "style", "gender"):
        assert name in field_names
    for name in ("group1", "value1", "group2", "value2", "group3", "value3"):
        assert name not in field_names

    assert shirt_m.gender == "any", "a constrained choice, not free text"


def test_parity_dead_columns_are_gone():
    """
    **Deprecate** MKS. `uniformpos.negativequantity` and `uniformitem.studentid`
    — a *student id on a catalogue item* — were referenced nowhere in the
    application.
    """
    sale_fields = {f.name for f in UniformSale._meta.get_fields()}
    assert "negativequantity" not in sale_fields

    variant_fields = {f.name for f in UniformVariant._meta.get_fields()}
    assert "studentid" not in variant_fields
    assert "student" not in variant_fields


def test_parity_timestamps_are_timestamps():
    """**Deprecate** MKS. `created_at varchar(200)` across the uniform tables."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'uniforms_%'
            AND column_name IN ('created_at', 'updated_at', 'sold_on', 'received_on')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        assert data_type in (
            "timestamp with time zone",
            "date",
        ), f"{table}.{column} is {data_type}"


def test_parity_a_catalogue_row_is_not_deleted(stocked_shirt_m, shop, chart, period):
    """
    **Improve** MKS. Deleting a `uniformitem` row left every past `uniformpos`
    row referring to an item that no longer existed: the sale could be listed
    but no longer said what had been sold.
    """
    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=1)
    pos_service.complete_sale(sale=sale, amount_tendered=Decimal("12.50"))

    catalogue_service.deactivate_variant(variant=stocked_shirt_m)

    line = UniformSaleLine.objects.get(sale=sale)
    assert line.variant.label == "School Shirt M White"


# ------------------------------------------------------------- permissions


def test_parity_the_uniform_permissions_are_the_uniform_permissions(
    cashier_client, teacher_client, stocked_shirt_m, shop
):
    """
    ★ **Deprecate** MKS.

    **24 of the module's 36 permission checks borrowed another module's code** —
    18 on Academics `class`, 4 on `section`, 2 on `types`. Blueprint §4.3
    recorded the consequence: the Cashier's granted uniform permissions had no
    effect, while a class teacher could reach the shop.

    Here the grant is what is checked.
    """
    from django.urls import reverse

    r = cashier_client.post(
        reverse("v1:uniforms:sale-list"),
        {"store": shop.pk, "customer_name": "Walk-in"},
        format="json",
    )
    assert r.status_code == 201, "the Cashier's grant works"

    r = teacher_client.get(reverse("v1:uniforms:sale-list"))
    assert r.status_code == 403, "and a teacher has no business here"


def test_parity_selling_is_not_a_view(admin_client, stocked_shirt_m, shop):
    """
    ★ **Deprecate** MKS. The sale itself happened inside `Uniformpos::index()`
    — a `GET` handler gated on `can_view`. Anyone who could look at the shop
    could sell from it.
    """
    from django.urls import reverse

    r = admin_client.get(reverse("v1:uniforms:sale-list"))
    assert r.status_code == 200
    assert r.data["count"] == 0, "listing sales creates nothing"


# ----------------------------------------------------------------- the ledger


def test_parity_the_shop_reaches_the_ledger(stocked_shirt_m, shop, chart, period):
    """
    ★ **Improve** MKS. The uniform shop posted nothing: its takings never
    reached the general ledger, and no sale line carried a cost, so the school
    could not say what the shop made.
    """
    from apps.finance.services import ledger_service

    sale = _sale(shop)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=4)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=Decimal("50.00"))

    assert sale.journal_entry is not None
    assert ledger_service.account_balance(chart["4100"])["balance"] == Decimal("50.0000")
    assert ledger_service.account_balance(chart["5000"])["balance"] == Decimal("32.0000")

    report = pos_service.sales_report()
    assert report["total_margin"] == Decimal("18.0000")


def test_parity_a_receipt_says_what_it_settled(
    stocked_shirt_m, shop, learner, chart, period
):
    """
    **Improve** MKS. A receipt was folded straight into `uniformstatement` as a
    row, so it could not be tied to the sale it paid for.
    """
    sale = _sale(shop, learner=learner)
    pos_service.add_line(sale=sale, variant=stocked_shirt_m, quantity=2)
    sale = pos_service.complete_sale(sale=sale, amount_tendered=ZERO, on_account=True)

    payment = pos_service.receive_payment(
        learner=learner,
        amount=Decimal("25.00"),
        allocations=[{"sale": sale.pk, "amount": Decimal("25.00")}],
    )
    assert payment.allocations.get().sale_id == sale.pk


def test_parity_a_financial_record_is_not_hard_deleted(learner, chart, period):
    """**Improve** MKS. Sales and receipts are soft-deleted; both are records."""
    payment = pos_service.receive_payment(learner=learner, amount=Decimal("10.00"))
    payment.delete()

    assert not UniformPayment.objects.filter(pk=payment.pk).exists()
    assert UniformPayment.all_objects.filter(pk=payment.pk).exists()
