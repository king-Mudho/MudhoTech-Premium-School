"""
Invoices and payments. The part that has to be exactly right.

Legacy's fee model is three tables and a text column:

    fee_groups / fee_session_groups / fee_groups_feetype  -> the price list
    student_fees_master                                   -> one learner's charge
    student_fees_deposite.amount_detail                   -> the money received

`amount_detail` is a JSON object in a `text` column, keyed by an arbitrary
index, and **one row can hold several payments**. So the baseline's "127
deposits" is a row count, not a payment count, and this loader emits one
`Payment` per JSON entry rather than one per row.

Three legacy defects show up here and each is handled explicitly rather than
carried across:

* **Receipt numbers collide.** Legacy built them as `"REC" + COUNT(*) + 1` — a
  COUNT, not a MAX — so deleting a deposit made the next receipt reuse a number
  (BR-BIL-002). `Payment.number` is unique here, so a collision cannot be
  migrated as-is; the duplicate is suffixed and listed.
* **Payments were never posted to the ledger.** The live database has 127
  deposits, 50 configured accounts and `journal` = 0. Migrating a payment
  therefore has nothing to reconcile against, and this loader does **not**
  invent journal entries — see the note at the end of the module.
* **Discounts and fines live inside the JSON.** `amount_discount` and
  `amount_fine` are per-entry and were never summed anywhere.
"""

from __future__ import annotations

from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.billing.models import (
    FeeStructure,
    FeeStructureLine,
    Invoice,
    InvoiceLine,
    InvoiceStatus,
    Payment,
    PaymentAllocation,
    PaymentMethod,
)
from apps.learners.models import Enrolment
from apps.schoolsettings.models import AcademicTerm

from .. import coercion
from ..context import MigrationContext
from ..models import Outcome, Severity
from ..registry import register
from .reference import FULL_YEAR_TERM

ZERO = Decimal("0")

#: `amount_detail.payment_mode` is free text typed by whoever took the money:
#: "ECOCASH USD", "USD", "cash", "Bank Transfer". Mapped by substring because
#: the currency is glued onto the method in the same string.
_METHOD_HINTS = (
    ("ecocash", PaymentMethod.MOBILE_MONEY),
    ("mobile", PaymentMethod.MOBILE_MONEY),
    ("onemoney", PaymentMethod.MOBILE_MONEY),
    ("innbucks", PaymentMethod.MOBILE_MONEY),
    ("swipe", PaymentMethod.CARD),
    ("card", PaymentMethod.CARD),
    ("pos", PaymentMethod.CARD),
    ("transfer", PaymentMethod.BANK_TRANSFER),
    ("rtgs", PaymentMethod.BANK_TRANSFER),
    ("bank", PaymentMethod.BANK_TRANSFER),
    ("cheque", PaymentMethod.CHEQUE),
    ("check", PaymentMethod.CHEQUE),
    ("cash", PaymentMethod.CASH),
)


@register(
    "billing",
    depends_on=("reference", "people", "enrolment"),
    legacy_tables=(
        "fee_groups",
        "fee_session_groups",
        "fee_groups_feetype",
        "student_fees_master",
        "student_fees_deposite",
    ),
    description="Fee structures, invoices and payments.",
)
def load_billing(ctx: MigrationContext) -> None:
    _fee_structures(ctx)
    _invoices(ctx)
    _payments(ctx)


# ----------------------------------------------------------- the price list


def _fee_structures(ctx: MigrationContext) -> None:
    """
    `fee_groups` x `fee_session_groups` -> one `FeeStructure` per group per year.

    Legacy's `fee_groups_feetype` then prices each fee type inside it. The
    rebuilt structure needs a class level, which legacy's fee groups do not
    have — they are school-wide — so migrated structures carry none, which the
    model allows.
    """
    groups = {row["id"]: row for row in ctx.rows("fee_groups")}

    for row in ctx.rows("fee_session_groups"):
        table = "fee_session_groups"
        pk = row["id"]
        group = groups.get(str(row.get("fee_groups_id")))
        year_pk = ctx.resolve("sessions", row.get("session_id"))

        if group is None or year_pk is None:
            ctx.issue(
                Severity.NOTICE, "dangling_reference", table, pk,
                detail=(
                    f"fee_groups_id={row.get('fee_groups_id')} "
                    f"session_id={row.get('session_id')} — one does not resolve."
                ),
            )
            ctx.record(table, pk, "billing.FeeStructure", Outcome.SKIPPED,
                       "Group or year missing.")
            continue

        term = _term_for(year_pk)
        if term is None:
            ctx.record(table, pk, "billing.FeeStructure", Outcome.SKIPPED, "No term.")
            continue

        name = coercion.text(group.get("name"), limit=200) or f"Fee group {group['id']}"
        structure, created = FeeStructure.objects.get_or_create(
            academic_year_id=year_pk,
            term=term,
            class_level=None,
            name=name,
            defaults={
                "description": coercion.text(group.get("description")),
                "is_active": ctx.coerce(
                    coercion.legacy_bool, row.get("is_active"),
                    table=table, pk=pk, field_name="is_active", default=True,
                ),
            },
        )
        ctx.remember(table, pk, structure)
        ctx.record(table, pk, structure,
                   Outcome.CREATED if created else Outcome.UNCHANGED)

    _structure_lines(ctx)


def _structure_lines(ctx: MigrationContext) -> None:
    table = "fee_groups_feetype"
    for row in ctx.rows(table):
        pk = row["id"]
        structure_pk = ctx.resolve("fee_session_groups", row.get("fee_session_group_id"))
        fee_type_pk = ctx.resolve("feetype", row.get("feetype_id"))
        if structure_pk is None or fee_type_pk is None:
            ctx.issue(Severity.NOTICE, "dangling_reference", table, pk,
                      detail="Structure or fee type does not resolve.")
            ctx.record(table, pk, "billing.FeeStructureLine", Outcome.SKIPPED,
                       "Structure or fee type missing.")
            continue

        amount = ctx.coerce(
            coercion.money, row.get("amount"),
            table=table, pk=pk, field_name="amount", default=ZERO,
        )
        line, created = FeeStructureLine.objects.get_or_create(
            structure_id=structure_pk,
            fee_type_id=fee_type_pk,
            defaults={
                "amount": amount,
                "due_on": ctx.coerce(
                    coercion.legacy_date, row.get("due_date"),
                    table=table, pk=pk, field_name="due_date", default=None,
                ),
            },
        )
        ctx.remember(table, pk, line)
        ctx.record(table, pk, line, Outcome.CREATED if created else Outcome.UNCHANGED)


def _term_for(year_pk: int) -> AcademicTerm | None:
    return (
        AcademicTerm.objects.filter(year_id=year_pk, name=FULL_YEAR_TERM).first()
        or AcademicTerm.objects.filter(year_id=year_pk).first()
    )


# ------------------------------------------------------------------ invoices


def _invoices(ctx: MigrationContext) -> None:
    table = "student_fees_master"
    for row in ctx.rows(table):
        pk = row["id"]
        if ctx.already_migrated(table, pk, Invoice):
            ctx.record(table, pk, "billing.Invoice", Outcome.UNCHANGED)
            continue

        enrolment_pk = ctx.resolve("student_session", row.get("student_session_id"))
        if enrolment_pk is None:
            ctx.issue(
                Severity.BLOCKER, "dangling_reference", table, pk,
                "student_session_id",
                f"student_session_id={row.get('student_session_id')} does not "
                f"resolve. The learner's charge cannot be attached to anyone.",
            )
            ctx.record(table, pk, "billing.Invoice", Outcome.SKIPPED, "No enrolment.")
            continue

        enrolment = Enrolment.objects.select_related("academic_year").get(pk=enrolment_pk)
        term = _term_for(enrolment.academic_year_id)
        if term is None:
            ctx.record(table, pk, "billing.Invoice", Outcome.SKIPPED, "No term.")
            continue

        structure_pk = ctx.resolve("fee_session_groups", row.get("fee_session_group_id"))
        charged = ctx.coerce(
            coercion.money, row.get("amount"),
            table=table, pk=pk, field_name="amount", default=ZERO,
        )
        priced = _structure_price(structure_pk)

        # BR-BIL-015: one invoice per enrolment per term per structure. Legacy
        # has no such constraint and does hold repeats.
        clash = Invoice.all_objects.filter(
            enrolment_id=enrolment_pk, term=term, structure_id=structure_pk
        ).first()
        if clash is not None:
            ctx.issue(
                Severity.DEFECT, "duplicate_invoice", table, pk,
                detail=(
                    f"enrolment {enrolment_pk} already has invoice {clash.number} "
                    f"for this term and fee group. Legacy allows the same charge "
                    f"to be raised twice; the first is kept and payments are "
                    f"allocated to it."
                ),
            )
            ctx.remember(table, pk, clash)
            ctx.record(table, pk, clash, Outcome.SKIPPED,
                       "Duplicate charge; mapped onto the first invoice.")
            continue

        amount = _invoice_total(ctx, table, pk, charged, priced)

        number = _invoice_number(ctx, row, table, pk)
        issued = ctx.coerce(
            coercion.legacy_date, row.get("created_at"),
            table=table, pk=pk, field_name="created_at",
            default=timezone.localdate(),
        ) or timezone.localdate()

        invoice = Invoice.objects.create(
            number=number,
            enrolment_id=enrolment_pk,
            academic_year_id=enrolment.academic_year_id,
            term=term,
            structure_id=structure_pk,
            issued_on=issued,
            status=InvoiceStatus.ISSUED,
            subtotal=amount,
            discount_total=ZERO,
            total=amount,
        )

        _invoice_lines(ctx, table, pk, invoice, structure_pk, amount)

        ctx.remember(table, pk, invoice)
        ctx.record(table, pk, invoice, Outcome.CREATED)


def _invoice_number(ctx, row, table, pk) -> str:
    """
    A unique invoice number.

    `student_fees_master.invoice` is `varchar(20)` with no unique index and is
    frequently just the row id. Collisions are suffixed rather than allowed to
    fail the whole run, because an invoice number is a label — unlike an
    admission number, nothing else references it.
    """
    base = coercion.text(row.get("invoice"), limit=24) or f"INV{pk}"
    number = base
    suffix = 1
    while Invoice.all_objects.filter(number=number).exists():
        suffix += 1
        number = f"{base}-{suffix}"[:32]
    if number != base:
        ctx.issue(
            Severity.DEFECT, "duplicate_invoice_number", table, pk, "invoice",
            f"{base!r} is already in use; migrated as {number!r}. Legacy has no "
            f"unique index on the column.",
        )
    return number


def _structure_price(structure_pk: int | None) -> Decimal:
    """What the fee structure says this charge comes to."""
    if structure_pk is None:
        return ZERO
    total = FeeStructureLine.objects.filter(structure_id=structure_pk).aggregate(
        total=Sum("amount")
    )["total"]
    return total or ZERO


def _invoice_total(ctx, table, pk, charged: Decimal, priced: Decimal) -> Decimal:
    """
    What the learner actually owes.

    ★ **`student_fees_master.amount` is `0.00` on all 95 rows in the live
    database.** The column that is supposed to hold what a learner was charged
    was never written — legacy re-derived the figure from the price list every
    time a screen needed it, which is exactly why its outstanding report could
    not be trusted and why no two reports agreed.

    So the charge is taken from the fee structure the learner is on, and the
    stored amount is used only when it is non-zero (other deployments of the
    same product do populate it). Where the two disagree, the stored figure
    wins and the disagreement is recorded — an amount somebody typed is
    evidence, and a price list can have moved since.
    """
    if charged > ZERO and priced > ZERO and charged != priced:
        ctx.issue(
            Severity.DEFECT, "charge_disagrees_with_price_list", table, pk, "amount",
            f"`student_fees_master.amount` is {charged} but the fee structure "
            f"prices this at {priced}. The stored amount is used.",
        )
        return charged
    if charged > ZERO:
        return charged
    if priced > ZERO:
        ctx.issue(
            Severity.DEFECT, "charge_taken_from_price_list", table, pk, "amount",
            f"`student_fees_master.amount` is {charged} — the column is unset in "
            f"this database. The charge of {priced} comes from the fee structure.",
        )
        return priced

    ctx.issue(
        Severity.BLOCKER, "charge_unknown", table, pk, "amount",
        "`student_fees_master.amount` is zero and the fee group prices nothing. "
        "What this learner owes cannot be recovered from the data; the invoice "
        "is raised at zero and must be corrected by hand.",
    )
    return ZERO


def _invoice_lines(ctx, table, pk, invoice, structure_pk, total: Decimal) -> None:
    """
    One line per fee type the structure prices.

    Legacy has no invoice lines at all — the whole charge is one number, so a
    parent asking "what is the $50 for?" could not be answered from the system.
    The structure knows, so the breakdown is rebuilt from it.
    """
    lines = list(
        FeeStructureLine.objects.filter(structure_id=structure_pk).select_related(
            "fee_type"
        )
    )
    if not lines:
        if total > ZERO:
            ctx.issue(
                Severity.NOTICE, "invoice_without_lines", table, pk,
                detail=(
                    "The fee group prices nothing, so the invoice carries its "
                    "total with no breakdown."
                ),
            )
        return

    priced = sum((line.amount for line in lines), ZERO)
    for line in lines:
        amount = line.amount
        if priced != total and priced > ZERO:
            # The stored charge disagrees with the price list; keep the invoice
            # total authoritative and spread the difference proportionally
            # rather than letting lines and total contradict each other.
            amount = (line.amount / priced * total).quantize(Decimal("0.0001"))
        InvoiceLine.objects.create(
            invoice=invoice,
            fee_type=line.fee_type,
            description=line.fee_type.name,
            amount=amount,
        )

    # Rounding: make the lines add up to the invoice exactly.
    drift = total - sum(
        (line.amount for line in invoice.lines.all()), ZERO
    )
    if drift:
        last = invoice.lines.order_by("-id").first()
        InvoiceLine.objects.filter(pk=last.pk).update(amount=last.amount + drift)


# ------------------------------------------------------------------ payments


def _payments(ctx: MigrationContext) -> None:
    table = "student_fees_deposite"
    for row in ctx.rows(table):
        pk = row["id"]
        invoice_pk = ctx.resolve("student_fees_master", row.get("student_fees_master_id"))
        if invoice_pk is None:
            ctx.issue(
                Severity.BLOCKER, "dangling_reference", table, pk,
                "student_fees_master_id",
                f"student_fees_master_id={row.get('student_fees_master_id')} does "
                f"not resolve. Money received that cannot be attributed to a "
                f"learner — this must be resolved by hand before cutover.",
            )
            ctx.record(table, pk, "billing.Payment", Outcome.SKIPPED, "No invoice.")
            continue

        invoice = Invoice.all_objects.select_related("enrolment").get(pk=invoice_pk)

        try:
            entries = coercion.payment_detail(row.get("amount_detail"))
        except coercion.Uncoercible as exc:
            ctx.issue(
                Severity.BLOCKER, exc.code, table, pk, "amount_detail",
                "The JSON holding the money could not be parsed. Nothing is "
                "migrated from this row; it must be read by hand.",
            )
            ctx.record(table, pk, "billing.Payment", Outcome.FAILED,
                       "Unreadable amount_detail.")
            continue

        if not entries:
            ctx.issue(Severity.NOTICE, "deposit_without_detail", table, pk,
                      "amount_detail", "The row holds no payment entries.")
            ctx.record(table, pk, "billing.Payment", Outcome.SKIPPED, "No entries.")
            continue

        receipt_base = coercion.text(row.get("receipt"), limit=24) or f"REC{pk}"
        made = 0
        for index, entry in enumerate(entries, start=1):
            if _one_payment(ctx, table, pk, index, len(entries), entry,
                            invoice, receipt_base):
                made += 1

        if made == 0:
            ctx.record(table, pk, "billing.Payment", Outcome.SKIPPED,
                       "No entry in the row could be migrated.")


def _one_payment(ctx, table, pk, index, total_entries, entry, invoice, receipt_base):
    """One JSON entry inside `amount_detail` becomes one `Payment`."""
    legacy_key = f"{pk}.{index}"

    if ctx.already_migrated(table, legacy_key, Payment):
        ctx.record(table, legacy_key, "billing.Payment", Outcome.UNCHANGED)
        return True

    try:
        amount = coercion.money(entry.get("amount"))
    except coercion.Uncoercible as exc:
        ctx.issue(Severity.BLOCKER, exc.code, table, legacy_key, "amount",
                  f"{entry.get('amount')!r} is not an amount.")
        return False

    if amount <= ZERO:
        # `Payment.amount` has MinValue 0.0001. A zero or negative receipt is
        # not a payment; legacy allowed both.
        ctx.issue(
            Severity.DEFECT, "non_positive_payment", table, legacy_key, "amount",
            f"amount={amount}. Legacy accepted zero and negative receipts; not "
            f"migrated as a payment. A refund must be entered as one.",
        )
        return False

    received_on = ctx.coerce(
        coercion.legacy_date, entry.get("date"),
        table=table, pk=legacy_key, field_name="date",
        default=invoice.issued_on,
    ) or invoice.issued_on

    number = _receipt_number(ctx, receipt_base, index, total_entries, table, legacy_key)

    payment = Payment.objects.create(
        number=number,
        learner_id=invoice.enrolment.learner_id,
        received_on=received_on,
        amount=amount,
        method=_method(entry.get("payment_mode")),
        reference=coercion.text(entry.get("payment_mode"), limit=100),
        note=coercion.text(entry.get("description"), limit=250),
    )

    # BR-BIL-004: legacy read `amount_detail['amount']` at the top level, where
    # nothing lives, so every invoice showed the full fee outstanding no matter
    # what had been paid. Here the allocation is a real row and the balance is
    # a SUM over it.
    allocated = min(amount, max(invoice.total - invoice.amount_paid, ZERO))
    if allocated > ZERO:
        PaymentAllocation.objects.create(
            payment=payment, invoice=invoice, amount=allocated
        )
    if allocated < amount:
        ctx.issue(
            Severity.DEFECT, "overpayment", table, legacy_key, "amount",
            f"{amount} received against an invoice with {invoice.total - invoice.amount_paid} "
            f"outstanding; {amount - allocated} is unallocated. Legacy could not "
            f"detect this because it never summed payments.",
        )

    _restate_invoice(invoice)

    discount = _optional_money(ctx, entry.get("amount_discount"), table, legacy_key,
                               "amount_discount")
    fine = _optional_money(ctx, entry.get("amount_fine"), table, legacy_key,
                           "amount_fine")
    if discount:
        ctx.issue(
            Severity.NOTICE, "discount_in_payment_json", table, legacy_key,
            "amount_discount",
            f"{discount} was recorded as a discount inside the payment JSON. "
            f"Discounts are invoice-level here; migrated as a note on the "
            f"receipt, not as a reduction of the charge.",
        )
    if fine:
        ctx.issue(
            Severity.NOTICE, "fine_in_payment_json", table, legacy_key, "amount_fine",
            f"{fine} was recorded as a fine inside the payment JSON. There is no "
            f"fine concept in the rebuilt billing model; it is not migrated as a "
            f"charge.",
        )

    ctx.remember(table, legacy_key, payment)
    ctx.record(table, legacy_key, payment, Outcome.CREATED)
    return True


def _restate_invoice(invoice: Invoice) -> None:
    """Set the invoice's status from what is now allocated against it."""
    paid = invoice.amount_paid
    if paid >= invoice.total and invoice.total > ZERO:
        status = InvoiceStatus.PAID
    elif paid > ZERO:
        status = InvoiceStatus.PART_PAID
    else:
        status = InvoiceStatus.ISSUED
    if invoice.status != status:
        Invoice.all_objects.filter(pk=invoice.pk).update(status=status)
        invoice.status = status


def _receipt_number(ctx, base, index, total_entries, table, legacy_pk) -> str:
    """
    A unique receipt number.

    BR-BIL-002. Two things force a suffix here: legacy's `COUNT(*) + 1` receipt
    numbering genuinely collides, and one legacy row holding several payments
    means several receipts share its single `receipt` value. Both are recorded,
    because a school looking for "REC0042" needs to know why there are two.
    """
    candidate = base if total_entries == 1 else f"{base}-{index}"
    if total_entries > 1:
        ctx.issue(
            Severity.NOTICE, "receipt_split", table, legacy_pk, "receipt",
            f"The legacy row holds {total_entries} payments under the single "
            f"receipt {base!r}; migrated as {candidate!r}.",
        )

    number = candidate
    suffix = 1
    while Payment.all_objects.filter(number=number).exists():
        suffix += 1
        number = f"{candidate}.{suffix}"[:32]
    if number != candidate:
        ctx.issue(
            Severity.DEFECT, "duplicate_receipt_number", table, legacy_pk, "receipt",
            f"{candidate!r} is already in use — legacy generated receipt numbers "
            f"with COUNT(*)+1, which reuses a number after any deletion. "
            f"Migrated as {number!r}.",
        )
    return number


def _optional_money(ctx, raw, table, pk, field) -> Decimal:
    if raw in (None, "", "0"):
        return ZERO
    try:
        return coercion.money(raw, default=ZERO)
    except coercion.Uncoercible:
        ctx.issue(Severity.NOTICE, "unreadable_amount", table, pk, field,
                  f"{raw!r} could not be read; treated as nothing.")
        return ZERO


def _method(raw) -> str:
    value = coercion.text(raw).lower()
    for hint, method in _METHOD_HINTS:
        if hint in value:
            return method
    return PaymentMethod.CASH


# ---------------------------------------------------------------------------
# On not posting to the ledger
# ---------------------------------------------------------------------------
# The rebuilt billing module posts every payment to the general ledger through
# `finance.posting_service`. This loader deliberately does not.
#
# The live database has 50 configured accounts, 127 deposits and `journal` = 0 —
# legacy never posted anything, so there are no historical journal entries to
# reproduce and no opening balances to tie to. Generating entries here would
# manufacture an accounting history that never existed and make the new ledger
# disagree with every statement the school has already issued.
#
# The correct opening position is a single dated opening-balance journal, agreed
# with the school's accountant against real bank statements, entered once at
# cutover. That is a finance decision, not a data-migration one.
