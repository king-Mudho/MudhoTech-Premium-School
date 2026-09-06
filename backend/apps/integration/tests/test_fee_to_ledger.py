"""
Enrol → invoice → pay → post → statement → trial balance.

The money spine. It starts in Learners, passes through Billing, lands in
Finance, and comes back out through Reporting — five modules, each of which
tests its own half and neither of which tests the join.

This is the flow the legacy system got wrong in every one of its parts:
`student_fees_master.amount` was never written, `amount_detail` was read at the
wrong nesting level so every balance showed the full fee, receipt numbers came
from `COUNT(*) + 1`, and nothing was ever posted to the ledger at all.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.billing.models import Invoice, InvoiceStatus, Payment, PaymentMethod
from apps.billing.services import invoicing_service, payment_service
from apps.finance.models import EntrySource, JournalEntry
from apps.finance.services import billing_posting_service, ledger_service

pytestmark = pytest.mark.django_db

ZERO = Decimal("0")


def assert_balances(trial_balance):
    """
    The invariant the whole ledger rests on.

    `trial_balance()` returns its own `balanced` flag; this checks the figures
    behind it too, so a bug in that flag cannot make every test pass. Legacy's
    trial balance took `max($debit, $credit)` per row, so it always balanced and
    therefore proved nothing.
    """
    assert trial_balance["total_debit"] == trial_balance["total_credit"], (
        f"trial balance out by "
        f"{trial_balance['total_debit'] - trial_balance['total_credit']}"
    )
    assert trial_balance["balanced"] is True
    return trial_balance


def test_a_fee_becomes_a_receivable_a_receipt_and_a_trial_balance(school):
    """
    One learner, one term, from enrolment to trial balance.

    Legacy could not do any leg of this: it had no invoice lines, no allocation
    rows, no posting, and a trial balance drawn from `max($debit, $credit)`.
    """
    enrolment = school["enrolments"][0]

    invoice = invoicing_service.raise_invoice(
        enrolment=enrolment, structure=school["structure"], issued_on=date(2026, 1, 12)
    )
    assert invoice.total == Decimal("350.0000")
    assert invoice.lines.count() == 2
    assert invoice.status == InvoiceStatus.ISSUED

    # The receivable exists in the ledger the moment the invoice is raised.
    receivable = ledger_service.account_balance(school["chart"]["1200"])
    assert receivable["debit"] - receivable["credit"] == Decimal("350.0000")

    payment = payment_service.receive_payment(
        learner=enrolment.learner,
        amount=Decimal("200"),
        received_on=date(2026, 1, 20),
        method=PaymentMethod.CASH,
        user=school["cashier"],
    )
    payment_service.auto_allocate(payment=payment, user=school["cashier"])

    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("200.0000")
    assert invoice.balance == Decimal("150.0000")
    assert invoice.status == InvoiceStatus.PART_PAID

    # ...and the ledger agrees with the invoice, without being told twice.
    cash = ledger_service.account_balance(school["chart"]["1000"])
    assert cash["debit"] - cash["credit"] == Decimal("200.0000")
    receivable = ledger_service.account_balance(school["chart"]["1200"])
    assert receivable["debit"] - receivable["credit"] == Decimal("150.0000")

    assert_balances(ledger_service.trial_balance())


def test_the_trial_balance_balances_after_every_billing_path(school):
    """
    The invariant the whole ledger rests on, exercised through the paths that
    write to it rather than by posting a hand-built entry.

    Legacy's trial balance used `max($debit, $credit)` per row, so it *always*
    balanced and therefore proved nothing.
    """
    from apps.billing.models import Discount, DiscountKind

    enrolment, other = school["enrolments"][0], school["enrolments"][1]

    invoice = invoicing_service.raise_invoice(
        enrolment=enrolment, structure=school["structure"], issued_on=date(2026, 1, 12)
    )
    second = invoicing_service.raise_invoice(
        enrolment=other, structure=school["structure"], issued_on=date(2026, 1, 12)
    )

    discount = Discount.objects.create(
        academic_year=school["year"], name="Staff child",
        kind=DiscountKind.PERCENT, value=Decimal("10"),
    )
    invoicing_service.apply_discount(invoice=invoice, discount=discount)

    invoicing_service.add_charge(
        invoice=second,
        fee_type=school["fee_types"]["levy"],
        amount=Decimal("25"),
        description="Late registration",
    )

    for target, amount, method in (
        (enrolment.learner, Decimal("100"), PaymentMethod.CASH),
        (other.learner, Decimal("375"), PaymentMethod.BANK_TRANSFER),
    ):
        payment = payment_service.receive_payment(
            learner=target, amount=amount, received_on=date(2026, 2, 2),
            method=method, user=school["cashier"],
        )
        payment_service.auto_allocate(payment=payment, user=school["cashier"])

    trial_balance = assert_balances(ledger_service.trial_balance())
    assert trial_balance["total_debit"] > ZERO, (
        "the trial balance is empty; nothing posted at all"
    )


def test_the_receivable_control_matches_the_sum_of_invoice_balances(school):
    """
    ★ The check legacy could not perform, because it had no control account.

    A subsidiary ledger that disagrees with its control is the classic
    accounting failure, and it is invisible until somebody reconciles them. Here
    both sides are computed independently and compared.
    """
    for enrolment in school["enrolments"]:
        invoicing_service.raise_invoice(
            enrolment=enrolment, structure=school["structure"],
            issued_on=date(2026, 1, 12),
        )

    payment = payment_service.receive_payment(
        learner=school["enrolments"][0].learner,
        amount=Decimal("125"),
        received_on=date(2026, 1, 20),
        method=PaymentMethod.MOBILE_MONEY,
        user=school["cashier"],
    )
    payment_service.auto_allocate(payment=payment, user=school["cashier"])

    subsidiary = sum(
        (invoice.balance for invoice in Invoice.objects.all()), ZERO
    )
    control = billing_posting_service.receivable_control_balance()

    assert subsidiary == control, (
        f"the learner ledger says {subsidiary} is owed and the control account "
        f"says {control}"
    )


def test_a_statement_and_the_ledger_tell_the_same_story(school):
    """
    A parent's statement and the accountant's ledger are two views of one fact.

    Legacy computed the statement in a view file with its own SQL, so the two
    could and did disagree — module 26 found 40 raw queries inside templates.
    """
    enrolment = school["enrolments"][0]
    invoicing_service.raise_invoice(
        enrolment=enrolment, structure=school["structure"], issued_on=date(2026, 1, 12)
    )
    payment = payment_service.receive_payment(
        learner=enrolment.learner, amount=Decimal("350"),
        received_on=date(2026, 1, 20), method=PaymentMethod.CASH,
        user=school["cashier"],
    )
    payment_service.auto_allocate(payment=payment, user=school["cashier"])

    statement = invoicing_service.learner_statement(
        learner=enrolment.learner, academic_year=school["year"]
    )
    assert statement["balance"] == ZERO
    assert statement["total_billed"] == Decimal("350.0000")
    assert statement["total_paid"] == Decimal("350.0000")

    receivable = ledger_service.account_balance(school["chart"]["1200"])
    assert receivable["debit"] - receivable["credit"] == ZERO

    invoice = Invoice.objects.get()
    assert invoice.status == InvoiceStatus.PAID


def test_income_is_recognised_when_the_invoice_is_raised_not_when_it_is_paid(
    school,
):
    """
    Accruals, end to end.

    Legacy recognised nothing at all, so this is new behaviour rather than
    preserved behaviour — and it is the difference between a school knowing what
    it has earned and knowing only what is in the till.
    """
    invoicing_service.raise_invoice(
        enrolment=school["enrolments"][0], structure=school["structure"],
        issued_on=date(2026, 1, 12),
    )

    statement = ledger_service.income_statement(
        date_from=date(2026, 1, 1), date_to=date(2026, 1, 31)
    )
    assert statement["total_income"] == Decimal("350.0000")

    # Nothing has been received yet.
    cash = ledger_service.account_balance(school["chart"]["1000"])
    assert cash["debit"] - cash["credit"] == ZERO


def test_a_closed_period_refuses_a_payment_taken_inside_it(school):
    """
    ★ The cross-module rule with the most to go wrong.

    Billing does not know about fiscal periods and Finance does not know about
    receipts, so "you cannot take money into a closed month" only holds if the
    posting path actually consults the period. Legacy had no periods at all.
    """
    from apps.finance.services import posting_service
    from apps.finance.services.posting_service import FinanceError

    invoicing_service.raise_invoice(
        enrolment=school["enrolments"][0], structure=school["structure"],
        issued_on=date(2026, 1, 12),
    )
    posting_service.close_period(period=school["period"], user=school["accountant"])

    with pytest.raises(FinanceError):
        payment_service.receive_payment(
            learner=school["enrolments"][0].learner,
            amount=Decimal("100"),
            received_on=date(2026, 2, 2),
            method=PaymentMethod.CASH,
            user=school["cashier"],
        )

    assert Payment.objects.count() == 0, (
        "the receipt was written even though the ledger refused it — the two "
        "modules are not in the same transaction"
    )


def test_reopening_a_period_lets_the_same_payment_through(school):
    """The other half: a refusal must be recoverable, not a dead end."""
    from apps.finance.services import posting_service

    invoicing_service.raise_invoice(
        enrolment=school["enrolments"][0], structure=school["structure"],
        issued_on=date(2026, 1, 12),
    )
    posting_service.close_period(period=school["period"], user=school["accountant"])
    posting_service.reopen_period(period=school["period"], user=school["accountant"])

    payment = payment_service.receive_payment(
        learner=school["enrolments"][0].learner,
        amount=Decimal("100"),
        received_on=date(2026, 2, 2),
        method=PaymentMethod.CASH,
        user=school["cashier"],
    )
    assert payment.pk is not None
    assert_balances(ledger_service.trial_balance())


def test_every_posted_entry_traces_back_to_the_document_that_caused_it(school):
    """
    ★ Provenance across the seam.

    An accountant looking at a ledger line must be able to find the receipt. In
    legacy there was nothing to find — the ledger was empty — and in most
    systems this is exactly where the audit trail is quietly dropped.
    """
    invoicing_service.raise_invoice(
        enrolment=school["enrolments"][0], structure=school["structure"],
        issued_on=date(2026, 1, 12),
    )
    payment = payment_service.receive_payment(
        learner=school["enrolments"][0].learner, amount=Decimal("50"),
        received_on=date(2026, 1, 20), method=PaymentMethod.CASH,
        user=school["cashier"],
    )
    payment_service.auto_allocate(payment=payment, user=school["cashier"])

    entries = JournalEntry.objects.all()
    assert entries.exists()

    # `source` says what kind of document caused the entry and `reference`
    # carries that document's number, which is unique — so a ledger line can be
    # walked back to the receipt it came from.
    for entry in entries:
        assert entry.source != "manual", (
            f"entry {entry.number} was written by a posting service but is "
            f"filed as a manual journal"
        )
        assert entry.reference, f"entry {entry.number} names no source document"

    assert entries.filter(
        source=EntrySource.BILLING_PAYMENT, reference=payment.number
    ).exists()
