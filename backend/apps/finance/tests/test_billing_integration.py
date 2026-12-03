"""
Billing posting to the General Ledger.

**In MKS nothing ever posts to the ledger.** `Studentfee` only ever *reads*
`journal` and `cashbook`; no code path writes a fee invoice or a receipt into
either. The trial balance was reconstructed from operational tables inside a
view file. So the ledger and the money actually collected were two unrelated
sets of numbers, and no reconciliation between them was possible even in
principle.

These tests assert that they now agree.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.finance.models import EntrySource, FinanceSettings, JournalEntry
from apps.finance.services import billing_posting_service, ledger_service

pytestmark = pytest.mark.django_db


@pytest.fixture
def posting_on(db, chart, period):
    """Auto-posting switched on, with a chart and an open period in place."""
    settings = FinanceSettings.load()
    settings.auto_post_billing = True
    settings.save()
    return settings


@pytest.fixture
def year(db):
    from apps.schoolsettings.models import AcademicYear

    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4), is_current=True
    )


@pytest.fixture
def term1(year):
    from apps.schoolsettings.models import AcademicTerm

    return AcademicTerm.objects.create(
        year=year, name="Term 1", sequence=1,
        start_date=date(2026, 1, 5), end_date=date(2026, 4, 2),
    )


@pytest.fixture
def grade4(db):
    from apps.academics.models import ClassLevel, ClassSection, Section

    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def learner(db, seeded):
    from apps.learners.models import Learner

    return Learner.objects.create(
        admission_no="ADM00001", first_name="Tanaka", last_name="Chikwati",
        gender="female", date_of_birth=date(2016, 4, 2),
    )


@pytest.fixture
def enrolment(learner, year, grade4):
    from apps.learners.models import Enrolment

    return Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def structure(year, term1):
    """Tuition 300 + Levy 50 = 350."""
    from apps.billing.models import FeeStructure, FeeStructureLine, FeeType

    fs = FeeStructure.objects.create(academic_year=year, term=term1, name="Term 1 Fees")
    for name, code, amount in [("Tuition", "TUI", "300"), ("Levy", "LEVY", "50")]:
        FeeStructureLine.objects.create(
            structure=fs,
            fee_type=FeeType.objects.create(name=name, code=code),
            amount=Decimal(amount),
        )
    return fs


def _raise(enrolment, structure, on=date(2026, 2, 1)):
    from apps.billing.services import invoicing_service

    return invoicing_service.raise_invoice(
        enrolment=enrolment, structure=structure, issued_on=on
    )


# ------------------------------------------------------------ the switch


def test_nothing_posts_while_auto_posting_is_off(chart, period, enrolment, structure):
    """The default. A school not using double entry is not blocked by it."""
    _raise(enrolment, structure)
    assert not JournalEntry.objects.filter(source=EntrySource.BILLING_INVOICE).exists()


def test_raising_an_invoice_posts_when_switched_on(posting_on, enrolment, structure, chart):
    """Dr Accounts Receivable 350, Cr Fee Income 350."""
    invoice = _raise(enrolment, structure)

    entry = JournalEntry.objects.get(source=EntrySource.BILLING_INVOICE)
    assert entry.reference == invoice.number
    assert entry.is_balanced
    assert entry.lines.get(account=chart["1200"]).debit == Decimal("350.0000")
    assert entry.lines.get(account=chart["4000"]).credit == Decimal("350.0000")


def test_receiving_a_payment_posts(posting_on, learner, enrolment, structure, chart):
    """Dr Cash on Hand 200, Cr Accounts Receivable 200."""
    from apps.billing.services import payment_service

    invoice = _raise(enrolment, structure)
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("200"),
        received_on=date(2026, 2, 15),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("200")}],
    )

    entry = JournalEntry.objects.get(source=EntrySource.BILLING_PAYMENT)
    assert entry.lines.get(account=chart["1000"]).debit == Decimal("200.0000")
    assert entry.lines.get(account=chart["1200"]).credit == Decimal("200.0000")


def test_a_bank_transfer_lands_in_the_bank_account(
    posting_on, learner, enrolment, structure, chart
):
    from apps.billing.services import payment_service

    _raise(enrolment, structure)
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("100"),
        method="bank_transfer",
        received_on=date(2026, 2, 15),
    )
    entry = JournalEntry.objects.get(source=EntrySource.BILLING_PAYMENT)
    assert entry.lines.get(account=chart["1100"]).debit == Decimal("100.0000")


# ------------------------------------------------------- the control account


def test_the_receivable_control_equals_what_learners_owe(
    posting_on, learner, enrolment, structure
):
    """
    ★ BR-FIN-042 — the check legacy could not perform at all, because its ledger
    received nothing to check against.
    """
    from apps.billing.services import payment_service

    invoice = _raise(enrolment, structure)
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("120"),
        received_on=date(2026, 2, 15),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("120")}],
    )

    invoice.refresh_from_db()
    outstanding = invoice.total - invoice.amount_paid
    assert outstanding == Decimal("230.0000")
    assert billing_posting_service.receivable_control_balance() == outstanding


def test_the_ledger_still_balances_after_billing_activity(
    posting_on, learner, enrolment, structure
):
    from apps.billing.services import payment_service

    invoice = _raise(enrolment, structure)
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("350"),
        received_on=date(2026, 2, 15),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("350")}],
    )
    assert ledger_service.trial_balance()["balanced"]


def test_a_foreign_currency_receipt_posts_its_base_amount(
    posting_on, learner, enrolment, structure, chart
):
    """
    The ledger is kept in the base currency, and the figure posted is the one the
    payment pinned at receipt time — so re-running this later cannot change it.
    """
    from apps.billing.services import payment_service
    from apps.currency.models import ExchangeRate
    from apps.schoolsettings.models import Currency

    Currency.objects.filter(is_base=True).exclude(code="USD").update(is_base=False)
    Currency.objects.update_or_create(
        code="USD", defaults={"name": "US Dollar", "symbol": "$", "is_base": True}
    )
    zar, _ = Currency.objects.update_or_create(
        code="ZAR", defaults={"name": "Rand", "symbol": "R", "is_base": False}
    )
    ExchangeRate.objects.create(
        currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1)
    )

    _raise(enrolment, structure)
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar,
        received_on=date(2026, 2, 15),
    )

    entry = JournalEntry.objects.get(source=EntrySource.BILLING_PAYMENT)
    assert entry.lines.get(account=chart["1000"]).debit == Decimal("100.0000")
    assert "ZAR" in entry.narration and "18" in entry.narration


# --------------------------------------------------------- failure behaviour


def test_a_missing_control_account_fails_the_whole_operation(
    posting_on, enrolment, structure, chart
):
    """
    BR-FIN-041. Never half of it: an invoice that exists in Billing but not in
    the ledger is precisely the divergence this module exists to prevent.
    """
    from apps.billing.models import Invoice
    from apps.finance.services.posting_service import FinanceError

    chart["1200"].is_active = False
    chart["1200"].save()

    with pytest.raises(FinanceError) as exc:
        _raise(enrolment, structure)
    assert exc.value.code == "chart_not_configured"
    assert not Invoice.objects.exists(), "the invoice rolled back with the posting"


def test_a_missing_fiscal_period_fails_loudly(posting_on, enrolment, structure, period):
    from apps.finance.services.posting_service import FinanceError

    with pytest.raises(FinanceError) as exc:
        _raise(enrolment, structure, on=date(2030, 1, 1))
    assert exc.value.code == "no_fiscal_period"


# ------------------------------------------------------------- the GL control


def test_unposted_documents_are_reported_when_posting_is_off(
    chart, period, enrolment, structure
):
    """
    The gap is visible rather than silent — which is the difference between this
    and legacy, where the ledger was permanently and invisibly disconnected.
    """
    invoice = _raise(enrolment, structure)
    rows = billing_posting_service.unposted_billing_documents()
    assert [r["number"] for r in rows] == [invoice.number]


def test_nothing_is_reported_once_everything_is_posted(
    posting_on, learner, enrolment, structure
):
    from apps.billing.services import payment_service

    _raise(enrolment, structure)
    payment_service.receive_payment(
        learner=learner, amount=Decimal("50"), received_on=date(2026, 2, 15)
    )
    assert billing_posting_service.unposted_billing_documents() == []


def test_gl_integrity_endpoint(accountant_client, chart, period, enrolment, structure):
    from django.urls import reverse

    _raise(enrolment, structure)
    r = accountant_client.get(reverse("v1:finance:gl-integrity"))
    assert r.status_code == 200
    assert r.data["auto_post_billing"] is False
    assert len(r.data["results"]) == 1
    assert r.data["results"][0]["kind"] == "invoice"


def test_applying_a_discount_posts_and_keeps_the_control_in_step(
    posting_on, enrolment, structure, year, chart
):
    """
    Dr Discounts Allowed, Cr Accounts Receivable.

    A discount is a cost the school bears, so it gets its own expense account
    rather than being netted off fee income where nobody can see it. Legacy
    tracked discounts only as a column inside a JSON blob — and never actually
    applied them, because `Studentfee::addstudentfee()` passed an undefined
    variable to the branch that would have marked them applied.
    """
    from apps.billing.models import Discount
    from apps.billing.services import invoicing_service

    invoice = _raise(enrolment, structure)
    discount = Discount.objects.create(
        academic_year=year, name="Staff child", kind="fixed", value=Decimal("50")
    )
    invoicing_service.apply_discount(invoice=invoice, discount=discount)

    entry = JournalEntry.objects.get(source=EntrySource.BILLING_DISCOUNT)
    assert entry.lines.get(account=chart["5100"]).debit == Decimal("50.0000")
    assert entry.lines.get(account=chart["1200"]).credit == Decimal("50.0000")

    invoice.refresh_from_db()
    assert invoice.total == Decimal("300.0000")
    assert billing_posting_service.receivable_control_balance() == Decimal("300.0000")
    assert ledger_service.trial_balance()["balanced"]


def test_cancelling_a_posted_invoice_reverses_its_entries(posting_on, enrolment, structure, year, chart):
    """
    A cancelled invoice is no longer owed, so the receivable control must drop
    by what it held: the invoice, its discount and any added charge are each
    reversed, and nothing is deleted.
    """
    from apps.billing.models import Discount
    from apps.billing.services import invoicing_service

    invoice = _raise(enrolment, structure)
    discount = Discount.objects.create(
        academic_year=year, name="Staff child", kind="fixed", value=Decimal("50")
    )
    invoicing_service.apply_discount(invoice=invoice, discount=discount)
    invoicing_service.add_charge(
        invoice=invoice, fee_type=structure.lines.first().fee_type, amount=Decimal("20")
    )
    assert billing_posting_service.receivable_control_balance() == Decimal("320.0000")

    invoicing_service.cancel_invoice(invoice=invoice)

    assert billing_posting_service.receivable_control_balance() == Decimal("0")
    assert ledger_service.trial_balance()["balanced"]
    originals = JournalEntry.objects.filter(reference=invoice.number).exclude(source=EntrySource.REVERSAL)
    assert originals.count() == 3
    assert all(hasattr(e, "reversed_by") for e in originals)
    assert billing_posting_service.unposted_billing_documents() == []


def test_cancelling_an_unposted_invoice_needs_no_ledger(chart, period, enrolment, structure):
    """With auto-posting off there is nothing to reverse, and cancelling still works."""
    from apps.billing.services import invoicing_service

    invoice = _raise(enrolment, structure)
    invoicing_service.cancel_invoice(invoice=invoice)
    invoice.refresh_from_db()
    assert invoice.status == "cancelled"
    assert not JournalEntry.objects.exists()
