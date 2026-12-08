"""
The uniform shop: selling, receipting, and a learner's account.

The arithmetic legacy got wrong three ways, in one method:

    $customer_change = $sellingprice - 0;   // change is the unit price
    'amount' => $amountpaid,                // the total is never computed
    'payment' => 0,                         // the method is hardcoded

BR-UNI-001  A line total is (quantity x price) less its discount.
BR-UNI-002  A sale total is the sum of its lines.
BR-UNI-003  Change is what was tendered less what is owed.
BR-UNI-004  A sale cannot exceed the stock held.
BR-UNI-005  Selling moves the stock, in the same transaction.
BR-UNI-006  A completed sale is voided, never edited.
BR-UNI-007  An unpaid sale sits on the learner's account.
BR-UNI-008  A sale posts revenue and cost of sales to the ledger.
BR-UNI-009  A sale is completed once and voided once, however often it is asked.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.uniforms.models import (
    SaleAllocation,
    SaleStatus,
    UniformPayment,
    UniformSale,
    UniformSaleLine,
)

QUANTUM = Decimal("0.0001")

#: Control accounts, from the seeded chart.
CASH_ON_HAND = "1000"
BANK = "1100"
LEARNER_RECEIVABLE = "1200"
INVENTORY = "1300"
UNIFORM_SALES = "4100"
COST_OF_UNIFORMS = "5000"


class UniformError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def compute_line(*, quantity, unit_price, discount_amount=ZERO) -> dict:
    """
    BR-UNI-001. The one calculation, used by the sale and by the UI preview.

    Legacy never multiplied by quantity anywhere in the POS.
    """
    quantity = int(quantity)
    unit_price = _q(unit_price)
    discount_amount = _q(discount_amount)

    if quantity <= 0:
        raise UniformError("quantity_not_positive", "A line needs a quantity above zero.")
    if unit_price < ZERO:
        raise UniformError("negative_price", "A price cannot be negative.")

    gross = _q(unit_price * quantity)
    if discount_amount > gross:
        raise UniformError(
            "discount_exceeds_line",
            f"A discount of {discount_amount} is more than the line's {gross}.",
        )
    return {
        "quantity": quantity,
        "unit_price": unit_price,
        "discount_amount": discount_amount,
        "line_total": _q(gross - discount_amount),
    }


@transaction.atomic
def recalculate(sale: UniformSale) -> UniformSale:
    """
    Re-derive the sale totals from its lines.

    Aggregated against the database rather than through `sale.lines.all()`,
    which returns a stale prefetch cache when the sale came from a queryset that
    prefetched — the defect caught in module 7.
    """
    lines = UniformSaleLine.objects.filter(sale=sale)
    totals = lines.aggregate(gross=Sum("line_total"), discount=Sum("discount_amount"))

    subtotal = ZERO
    for line in lines:
        subtotal += _q(line.unit_price * line.quantity)

    sale.subtotal = subtotal
    sale.discount_total = totals["discount"] or ZERO
    sale.total = totals["gross"] or ZERO
    fields = ["subtotal", "discount_total", "total", "updated_at"]

    # A walk-in's cash is recorded on the sale itself, because there is no
    # account to allocate against; only a learner's sale derives what has been
    # paid from its allocations.
    if sale.learner_id is not None:
        sale.amount_paid = sale.allocations.aggregate(t=Sum("amount"))["t"] or ZERO
        fields.insert(3, "amount_paid")

    sale.save(update_fields=fields)
    return sale


@transaction.atomic
def start_sale(
    *, store, learner=None, customer_name="", sold_on=None, user=None
) -> UniformSale:
    """
    Open a draft sale owned by whoever started it.

    Legacy held drafts in `uniformpostemp` — a global table with no owning user
    — so two cashiers serving at once interleaved their baskets.
    """
    if learner is None and not customer_name.strip():
        raise UniformError(
            "no_customer", "A sale needs a learner or a customer name."
        )
    # BR-UNI-004. The stock leaves on the sale's date; it cannot leave in the future.
    if sold_on is not None and sold_on > timezone.localdate():
        raise UniformError("in_the_future", "A sale cannot be dated in the future.")

    from apps.schoolsettings.services import numbering_service

    return UniformSale.objects.create(
        number=numbering_service.allocate("uniform_receipt"),
        learner=learner,
        customer_name=customer_name.strip(),
        store=store,
        sold_on=sold_on or timezone.localdate(),
        sold_by=user,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def add_line(*, sale, variant, quantity, discount_amount=ZERO, user=None):
    """
    Put a garment in the basket.

    BR-UNI-004 — checked against real stock from module 15. Legacy did
    `$leftquantity = $quantity2 - $quantityuser` with no guard and wrote the
    result back, so overselling stored a negative.
    """
    from apps.inventory.services import stock_service

    if sale.status != SaleStatus.DRAFT:
        raise UniformError(
            "sale_not_draft",
            f"{sale.number} is {sale.get_status_display().lower()} and cannot be changed.",
        )
    if not variant.is_active:
        raise UniformError("variant_inactive", f"{variant.label} is not on sale.")

    # What can leave on the sale's own date without the shop going negative on
    # any later day (BR-INV-003): checking today's stock let a backdated sale
    # through to fail with a server error at completion.
    available = stock_service.available_from(
        variant.item, store=sale.store, day=sale.sold_on
    )
    already = (
        UniformSaleLine.objects.filter(sale=sale, variant=variant).aggregate(
            t=Sum("quantity")
        )["t"]
        or 0
    )
    if already + int(quantity) > available:
        raise UniformError(
            "insufficient_stock",
            f"Only {available} of {variant.label} in {sale.store.name}.",
        )

    computed = compute_line(
        quantity=quantity,
        unit_price=variant.selling_price,
        discount_amount=discount_amount,
    )
    line = UniformSaleLine.objects.create(
        sale=sale,
        variant=variant,
        unit_cost=_q(variant.item.unit_cost),
        created_by=user,
        updated_by=user,
        **computed,
    )
    recalculate(sale)
    return line


@transaction.atomic
def remove_line(*, sale, line_id):
    if sale.status != SaleStatus.DRAFT:
        raise UniformError("sale_not_draft", f"{sale.number} is no longer a draft.")
    deleted, _ = UniformSaleLine.objects.filter(sale=sale, pk=line_id).delete()
    if not deleted:
        raise UniformError("line_not_found", "That line is not on this sale.")
    recalculate(sale)


@transaction.atomic
def complete_sale(
    *, sale, amount_tendered=ZERO, payment_method="cash", on_account=False, user=None
) -> UniformSale:
    """
    Take the money, move the stock, post the ledger.

    ★ BR-UNI-003. Change is `tendered − total`. Legacy set it to the selling
    price of one unit minus a literal zero.
    """
    from apps.inventory.models import MovementKind
    from apps.inventory.services import stock_service
    from apps.inventory.services.stock_service import InventoryError

    # BR-UNI-009. Work from the sale as it stands, locked: a second click on
    # Complete holding an older copy sold the stock and posted the ledger twice.
    sale = UniformSale.objects.select_for_update().get(pk=sale.pk)
    if sale.status != SaleStatus.DRAFT:
        raise UniformError("sale_not_draft", f"{sale.number} is already completed.")
    if not sale.lines.exists():
        raise UniformError("sale_is_empty", "There is nothing in this sale.")

    recalculate(sale)
    sale.refresh_from_db()

    amount_tendered = _q(amount_tendered)
    if on_account:
        if sale.learner_id is None:
            raise UniformError(
                "no_account",
                "Only a learner can buy on account — a walk-in must pay.",
            )
        paid = amount_tendered
    else:
        if amount_tendered < sale.total:
            raise UniformError(
                "insufficient_tender",
                f"{sale.total} is owed and {amount_tendered} was tendered.",
            )
        paid = sale.total

    # BR-UNI-005 — the stock leaves in the same transaction as the sale.
    for line in sale.lines.select_related("variant__item"):
        try:
            stock_service.record_movement(
                item=line.variant.item,
                store=sale.store,
                kind=MovementKind.ISSUE,
                quantity=line.quantity,
                moved_on=sale.sold_on,
                reference=sale.number,
                note=f"Uniform sale {sale.number}",
                user=user,
            )
        except InventoryError as exc:
            # Stock sold elsewhere since the line was added: a refusal, not a 500.
            raise UniformError(exc.code, exc.message) from exc

    sale.amount_tendered = amount_tendered
    sale.payment_method = payment_method
    sale.status = SaleStatus.COMPLETED
    sale.updated_by = user
    sale.save(
        update_fields=[
            "amount_tendered", "payment_method", "status", "updated_by", "updated_at"
        ]
    )

    if paid > ZERO:
        _record_counter_payment(sale=sale, amount=min(paid, sale.total), user=user)

    _post_sale(sale=sale, user=user)
    sale.refresh_from_db()
    return sale


@transaction.atomic
def _record_counter_payment(*, sale, amount, user=None):
    """Money taken at the counter, allocated to the sale it settles."""
    from apps.schoolsettings.services import numbering_service

    if sale.learner_id is None:
        # A walk-in pays in full at the counter; there is no account to track,
        # so the sale records what was paid without a separate payment row.
        sale.amount_paid = _q(amount)
        sale.save(update_fields=["amount_paid", "updated_at"])
        return None

    payment = UniformPayment.objects.create(
        number=numbering_service.allocate("uniform_payment"),
        learner=sale.learner,
        received_on=sale.sold_on,
        amount=_q(amount),
        method=sale.payment_method or "cash",
        reference=sale.number,
        received_by=user,
        created_by=user,
        updated_by=user,
    )
    # No posting here: the sale's own entry already debited the cash taken.
    allocate(payment=payment, sale=sale, amount=_q(amount), user=user)
    return payment


@transaction.atomic
def void_sale(*, sale, reason="", user=None) -> UniformSale:
    """
    BR-UNI-006. A completed sale is voided, not edited: the stock goes back and
    the ledger posting is reversed, so both stay explicable.
    """
    from apps.inventory.models import MovementKind
    from apps.inventory.services import stock_service

    # BR-UNI-009. Locked and re-read, so a second void returns the stock once.
    sale = UniformSale.objects.select_for_update().get(pk=sale.pk)
    if sale.status == SaleStatus.VOIDED:
        return sale
    if sale.status == SaleStatus.DRAFT:
        raise UniformError(
            "sale_is_draft", "Discard a draft rather than voiding it."
        )
    if sale.amount_paid > ZERO:
        raise UniformError(
            "sale_has_payments",
            f"{sale.number} has {sale.amount_paid} against it. Reverse the "
            "allocation before voiding.",
        )

    for line in sale.lines.select_related("variant__item"):
        stock_service.record_movement(
            item=line.variant.item,
            store=sale.store,
            kind=MovementKind.RETURN,
            quantity=line.quantity,
            moved_on=timezone.localdate(),
            reference=sale.number,
            note=f"Void of {sale.number}",
            user=user,
        )

    if sale.journal_entry_id:
        from apps.finance.services import posting_service

        posting_service.reverse_entry(entry=sale.journal_entry, user=user)

    sale.status = SaleStatus.VOIDED
    sale.note = reason or sale.note
    sale.updated_by = user
    sale.save(update_fields=["status", "note", "updated_by", "updated_at"])
    return sale


def _post_sale(*, sale, user=None):
    """
        Dr Cash / Learner receivable     total
            Cr Uniform sales             total
        Dr Cost of uniforms sold         cost
            Cr Inventory                 cost

    Legacy posted nothing, and had no cost on a sale line at all, so the shop's
    margin was unknowable.
    """
    from apps.finance.models import Account
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    if sale.total <= ZERO:
        return None

    def account(code):
        obj = Account.objects.filter(code=code, is_active=True).first()
        if obj is None:
            raise UniformError(
                "chart_not_configured",
                f"Account {code} is missing from the chart of accounts.",
            )
        return obj

    cost_total = ZERO
    for line in sale.lines.all():
        cost_total += _q(line.unit_cost * line.quantity)

    # Whatever was not paid at the counter sits on the learner's account.
    paid_now = min(sale.amount_paid, sale.total)
    on_account = _q(sale.total - paid_now)

    lines = []
    sequence = 0
    if paid_now > ZERO:
        lines.append(
            {
                "account": account(
                    CASH_ON_HAND if sale.payment_method == "cash" else BANK
                ),
                "debit": paid_now,
                "description": f"Uniform sale {sale.number}",
                "sequence": sequence,
            }
        )
        sequence += 1
    if on_account > ZERO:
        lines.append(
            {
                "account": account(LEARNER_RECEIVABLE),
                "debit": on_account,
                "description": f"Uniforms on account — {sale.number}",
                "sequence": sequence,
            }
        )
        sequence += 1
    lines.append(
        {
            "account": account(UNIFORM_SALES),
            "credit": sale.total,
            "description": f"Uniform sales — {sale.number}",
            "sequence": sequence,
        }
    )
    sequence += 1

    if cost_total > ZERO:
        lines.append(
            {
                "account": account(COST_OF_UNIFORMS),
                "debit": cost_total,
                "description": "Cost of uniforms sold",
                "sequence": sequence,
            }
        )
        lines.append(
            {
                "account": account(INVENTORY),
                "credit": cost_total,
                "description": "Stock relieved",
                "sequence": sequence + 1,
            }
        )

    try:
        entry = posting_service.create_entry(
            entry_date=sale.sold_on,
            narration=f"Uniform sale {sale.number}"[:400],
            reference=sale.number,
            lines=lines,
            user=user,
        )
    except FinanceError as exc:
        raise UniformError(exc.code, exc.message) from exc

    sale.journal_entry = entry
    sale.save(update_fields=["journal_entry", "updated_at"])
    return entry


# ---------------------------------------------------------------- receipting


@transaction.atomic
def receive_payment(
    *, learner, amount, received_on=None, method="cash", reference="", note="",
    allocations=None, user=None,
) -> UniformPayment:
    """Money against a learner's uniform account."""
    from apps.schoolsettings.services import numbering_service

    amount = _q(amount)
    if amount <= ZERO:
        raise UniformError("amount_not_positive", "A payment must be above zero.")

    payment = UniformPayment.objects.create(
        number=numbering_service.allocate("uniform_payment"),
        learner=learner,
        received_on=received_on or timezone.localdate(),
        amount=amount,
        method=method,
        reference=reference,
        note=note,
        received_by=user,
        created_by=user,
        updated_by=user,
    )
    for entry in allocations or []:
        sale = UniformSale.objects.filter(pk=entry["sale"]).first()
        if sale is None:
            raise UniformError("sale_not_found", "That sale does not exist.")
        allocate(payment=payment, sale=sale, amount=entry["amount"], user=user)

    _post_payment(payment=payment, user=user)
    return payment


@transaction.atomic
def allocate(*, payment, sale, amount, user=None):
    """Apply part of a payment to one sale, bounded on both sides."""
    amount = _q(amount)
    if amount <= ZERO:
        raise UniformError("amount_not_positive", "An allocation must be above zero.")
    if sale.learner_id != payment.learner_id:
        raise UniformError(
            "learner_mismatch", "That sale belongs to a different learner."
        )
    if sale.status != SaleStatus.COMPLETED:
        raise UniformError(
            "sale_not_completed", "Money can only be allocated to a completed sale."
        )

    allocated = payment.allocations.aggregate(t=Sum("amount"))["t"] or ZERO
    if amount > payment.amount - allocated:
        raise UniformError(
            "exceeds_payment",
            f"Only {payment.amount - allocated} of {payment.number} is unallocated.",
        )
    if amount > sale.balance:
        raise UniformError(
            "exceeds_sale_balance",
            f"{sale.number} only has {sale.balance} outstanding.",
        )

    allocation = SaleAllocation.objects.create(
        payment=payment, sale=sale, amount=amount, created_by=user, updated_by=user
    )
    recalculate(sale)
    return allocation


def _post_payment(*, payment, user=None):
    """Dr Cash/Bank, Cr Learner receivable."""
    from apps.finance.models import Account
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    def account(code):
        obj = Account.objects.filter(code=code, is_active=True).first()
        if obj is None:
            raise UniformError(
                "chart_not_configured",
                f"Account {code} is missing from the chart of accounts.",
            )
        return obj

    try:
        entry = posting_service.create_entry(
            entry_date=payment.received_on,
            narration=f"Uniform payment {payment.number}",
            reference=payment.number,
            lines=[
                {
                    "account": account(
                        CASH_ON_HAND if payment.method == "cash" else BANK
                    ),
                    "debit": payment.amount,
                    "sequence": 0,
                },
                {
                    "account": account(LEARNER_RECEIVABLE),
                    "credit": payment.amount,
                    "sequence": 1,
                },
            ],
            user=user,
        )
    except FinanceError as exc:
        raise UniformError(exc.code, exc.message) from exc

    payment.journal_entry = entry
    payment.save(update_fields=["journal_entry", "updated_at"])
    return entry


# ------------------------------------------------------------------- reports


def statement(*, learner, date_from=None, date_to=None):
    """
    A learner's uniform account, with a running balance.

    Legacy's `uniformstatement` stored the balance in a `decimal(10,0)` — no
    cents — and wrote a row per event with the running figure baked in.
    """
    sales = learner.uniform_sales.filter(status=SaleStatus.COMPLETED)
    payments = learner.uniform_payments.all()

    # BR-UNI-007. What was owed before the window opens, so the closing balance
    # is what the learner owes whatever dates are chosen.
    opening = ZERO
    if date_from:
        opening = (
            sales.filter(sold_on__lt=date_from).aggregate(t=Sum("total"))["t"] or ZERO
        ) - (
            payments.filter(received_on__lt=date_from).aggregate(t=Sum("amount"))["t"]
            or ZERO
        )
    if date_from:
        sales = sales.filter(sold_on__gte=date_from)
        payments = payments.filter(received_on__gte=date_from)
    if date_to:
        sales = sales.filter(sold_on__lte=date_to)
        payments = payments.filter(received_on__lte=date_to)

    rows = [
        {
            "date": sale.sold_on,
            "kind": "sale",
            "reference": sale.number,
            "description": f"{sale.lines.count()} item(s)",
            "amount": sale.total,
        }
        for sale in sales
    ] + [
        {
            "date": payment.received_on,
            "kind": "payment",
            "reference": payment.number,
            "description": payment.reference or payment.note,
            "amount": -payment.amount,
        }
        for payment in payments
    ]
    rows.sort(key=lambda row: (row["date"], row["reference"]))

    running = opening
    for row in rows:
        running += row["amount"]
        row["balance"] = running

    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "date_from": date_from,
        "date_to": date_to,
        "opening_balance": opening,
        "rows": rows,
        "closing_balance": running,
    }


def sales_report(*, date_from=None, date_to=None, store=None):
    """
    What the shop sold, and what it made on it.

    ★ Legacy had no cost on a sale line, so the margin was unknowable.
    """
    sales = UniformSale.objects.filter(status=SaleStatus.COMPLETED).prefetch_related(
        "lines"
    )
    if date_from:
        sales = sales.filter(sold_on__gte=date_from)
    if date_to:
        sales = sales.filter(sold_on__lte=date_to)
    if store is not None:
        sales = sales.filter(store=store)

    rows = []
    revenue = ZERO
    cost = ZERO
    for sale in sales.order_by("sold_on", "number"):
        sale_cost = ZERO
        units = 0
        for line in sale.lines.all():
            sale_cost += _q(line.unit_cost * line.quantity)
            units += line.quantity
        rows.append(
            {
                "sale": sale.pk,
                "number": sale.number,
                "date": sale.sold_on,
                "customer": sale.learner.full_name if sale.learner_id else sale.customer_name,
                "units": units,
                "total": sale.total,
                "cost": sale_cost,
                "margin": _q(sale.total - sale_cost),
                "paid": sale.amount_paid,
                "balance": sale.balance,
            }
        )
        revenue += sale.total
        cost += sale_cost

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total_revenue": revenue,
        "total_cost": cost,
        "total_margin": _q(revenue - cost),
    }
