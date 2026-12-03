"""
Posting Billing activity to the General Ledger.

**This is the module's largest single departure from legacy.** In MKS nothing
ever posts to the ledger: `Studentfee` only ever *reads* `journal` and
`cashbook`, and the trial balance is reconstructed inside a 1,400-line view file
that re-aggregates fee invoices, customer invoices, uniform sales, discounts and
fines and hand-assigns each total to a GL code. The ledger and the operational
data were two unrelated sets of numbers that could never be reconciled — because
neither was derived from the other.

Here, raising an invoice and receiving a payment each produce a real balanced
journal entry:

    Invoice raised    Dr  Accounts Receivable    Cr  Fee Income
    Payment received  Dr  Cash / Bank            Cr  Accounts Receivable
    Discount applied  Dr  Discounts Allowed      Cr  Accounts Receivable

BR-FIN-040  Billing activity posts to the ledger automatically.
BR-FIN-041  A posting failure fails the whole operation — never half of it.
BR-FIN-042  The control account balance equals total outstanding fees.
"""

from __future__ import annotations

from django.db import transaction

from apps.core.fields import ZERO
from apps.finance.models import Account, EntrySource
from apps.finance.services import posting_service
from apps.finance.services.posting_service import FinanceError

#: Well-known accounts the postings need. Seeded by `seed_chart_of_accounts`.
RECEIVABLE = "1200"
FEE_INCOME = "4000"
DISCOUNTS_ALLOWED = "5100"
CASH_ON_HAND = "1000"
BANK = "1100"


class ChartNotConfigured(FinanceError):
    """
    A required control account is missing.

    Raised rather than skipped: silently not posting is exactly how legacy ended
    up with a ledger that bore no relation to the money actually collected.
    """

    def __init__(self, code):
        super().__init__(
            "chart_not_configured",
            f"Account {code} is missing from the chart of accounts. Run "
            "`manage.py seed_chart_of_accounts` or create it before posting.",
        )


def _account(code) -> Account:
    account = Account.objects.filter(code=code, is_active=True).first()
    if account is None:
        raise ChartNotConfigured(code)
    return account


def account_for_payment_method(method, tender_currency=None) -> Account:
    """
    Which cash or bank account a receipt lands in.

    Cash over the counter goes to cash on hand; everything else settles through
    the bank. Legacy recorded a free-text `payment_mode` and never mapped it to
    an account at all.
    """
    code = CASH_ON_HAND if method == "cash" else BANK
    return _account(code)


@transaction.atomic
def post_invoice(*, invoice, user=None):
    """
    Dr Accounts Receivable, Cr Fee Income — for the invoice net of discount.

    Posting the net means the receivable control account always equals what the
    learners actually owe, which is the check in BR-FIN-042.
    """
    amount = invoice.total
    if amount <= ZERO:
        return None

    return posting_service.create_entry(
        entry_date=invoice.issued_on,
        narration=f"Invoice {invoice.number} — {invoice.enrolment.learner.full_name}",
        reference=invoice.number,
        source=EntrySource.BILLING_INVOICE,
        lines=[
            {"account": _account(RECEIVABLE), "debit": amount, "sequence": 0},
            {"account": _account(FEE_INCOME), "credit": amount, "sequence": 1},
        ],
        user=user,
    )


@transaction.atomic
def post_payment(*, payment, user=None):
    """
    Dr Cash/Bank, Cr Accounts Receivable.

    The base-currency amount is used, because that is what the ledger is kept in
    — and it is the figure the payment pinned at receipt time using the rate then
    in force, so re-running this later cannot change it.
    """
    amount = payment.amount
    if amount <= ZERO:
        return None

    cash_account = account_for_payment_method(payment.method)
    narration = f"Receipt {payment.number} — {payment.learner.full_name}"
    if payment.tender_currency_id:
        narration += (
            f" ({payment.tender_amount} {payment.tender_currency.code} "
            f"@ {payment.exchange_rate.rate})"
        )

    return posting_service.create_entry(
        entry_date=payment.received_on,
        narration=narration[:400],
        reference=payment.number,
        source=EntrySource.BILLING_PAYMENT,
        lines=[
            {"account": cash_account, "debit": amount, "sequence": 0},
            {"account": _account(RECEIVABLE), "credit": amount, "sequence": 1},
        ],
        user=user,
    )


@transaction.atomic
def post_discount(*, invoice, amount, note="", user=None):
    """
    Dr Discounts Allowed, Cr Accounts Receivable.

    A discount is a cost the school bears, not a reduction in income — so it gets
    its own expense account rather than being netted off fee income where nobody
    can see it. Legacy tracked discounts only as a column inside a JSON blob.
    """
    if amount <= ZERO:
        return None

    return posting_service.create_entry(
        entry_date=invoice.issued_on,
        narration=f"Discount on {invoice.number}{f' — {note}' if note else ''}"[:400],
        reference=invoice.number,
        source=EntrySource.BILLING_DISCOUNT,
        lines=[
            {"account": _account(DISCOUNTS_ALLOWED), "debit": amount, "sequence": 0},
            {"account": _account(RECEIVABLE), "credit": amount, "sequence": 1},
        ],
        user=user,
    )


def post_invoice_charge(*, invoice, amount, income_code, note="", user=None):
    """
    Dr Accounts Receivable, Cr <income account>.

    A charge added to an invoice that has already been posted. `post_invoice`
    recorded the original total, so the delta has to reach the ledger on its own
    or the receivable control stops agreeing with the outstanding total — the
    mirror image of `post_discount`.
    """
    if amount <= ZERO:
        return None

    return posting_service.create_entry(
        entry_date=invoice.issued_on,
        narration=f"Charge on {invoice.number}{f' — {note}' if note else ''}"[:400],
        reference=invoice.number,
        source=EntrySource.BILLING_INVOICE,
        lines=[
            {"account": _account(RECEIVABLE), "debit": amount, "sequence": 0},
            {"account": _account(income_code), "credit": amount, "sequence": 1},
        ],
        user=user,
    )


@transaction.atomic
def reverse_invoice(*, invoice, on_date=None, user=None):
    """
    Reverse everything an invoice put in the ledger, when it is cancelled.

    The invoice, its added charges and its discounts each posted their own
    entry under the invoice number; each is reversed with a mirror entry dated
    the day of cancellation, so the receivable control drops by exactly what the
    invoice still held. Nothing is deleted. Done whether or not auto-posting is
    on now: if the entries exist, the ledger has to forget the invoice too.
    """
    from django.utils import timezone

    from apps.finance.models import EntryStatus, JournalEntry

    entries = JournalEntry.objects.select_for_update().filter(
        reference=invoice.number,
        source__in=(EntrySource.BILLING_INVOICE, EntrySource.BILLING_DISCOUNT),
        status=EntryStatus.POSTED,
    ).order_by("id")
    on_date = on_date or timezone.localdate()
    return [posting_service.reverse_entry(entry=e, on_date=on_date, user=user) for e in entries]


def receivable_control_balance(*, as_of=None):
    """
    What the ledger says learners owe.

    Compared against Billing's own outstanding total in the parity suite: if the
    two ever disagree, a posting has been missed. Legacy could not perform this
    check at all, since its ledger received nothing.
    """
    from apps.finance.services.ledger_service import account_balance

    return account_balance(_account(RECEIVABLE), as_of=as_of)["balance"]


def auto_post_enabled() -> bool:
    """
    Whether Billing should post to the ledger.

    Off by default. A school that has not adopted double-entry must not have its
    invoicing blocked by an accounting requirement it is not using — but when the
    switch is on, a missing account or period raises rather than skipping.
    """
    from apps.finance.models import FinanceSettings

    return FinanceSettings.load().auto_post_billing


def unposted_billing_documents(*, date_from=None, date_to=None):
    """
    Every billing document with no journal entry behind it.

    The control that keeps auto-posting honest. Whether posting is switched off,
    was switched on midway, or failed for a document, the gap shows up here
    rather than being discovered at year end.
    """
    from apps.billing.models import Invoice, InvoiceStatus, Payment
    from apps.finance.models import IN_LEDGER_STATUSES, JournalEntry

    def _posted_references(source):
        return set(
            JournalEntry.objects.filter(
                source=source, status__in=IN_LEDGER_STATUSES
            ).values_list("reference", flat=True)
        )

    invoices = Invoice.objects.exclude(status=InvoiceStatus.CANCELLED)
    payments = Payment.objects.all()
    if date_from:
        invoices = invoices.filter(issued_on__gte=date_from)
        payments = payments.filter(received_on__gte=date_from)
    if date_to:
        invoices = invoices.filter(issued_on__lte=date_to)
        payments = payments.filter(received_on__lte=date_to)

    invoice_refs = _posted_references(EntrySource.BILLING_INVOICE)
    payment_refs = _posted_references(EntrySource.BILLING_PAYMENT)

    rows = [
        {
            "kind": "invoice",
            "number": invoice.number,
            "date": invoice.issued_on,
            "amount": invoice.total,
        }
        for invoice in invoices.only("number", "issued_on", "total")
        if invoice.number not in invoice_refs
    ]
    rows += [
        {
            "kind": "payment",
            "number": payment.number,
            "date": payment.received_on,
            "amount": payment.amount,
        }
        for payment in payments.only("number", "received_on", "amount")
        if payment.number not in payment_refs
    ]
    rows.sort(key=lambda row: (row["date"], row["number"]))
    return rows
