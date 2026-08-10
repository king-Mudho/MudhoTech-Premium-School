"""
Functional parity — Protocol Step 7.

Billing is the module the whole Phase 1 audit pointed at. Legacy contains four
live defects here, so most of this file asserts a deliberate DEPARTURE from
legacy behaviour, not a reproduction of it.

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong or absent
  DEPRECATE — legacy behaviour deliberately not carried forward

Legacy sources re-read during Step 1:
  mks/application/controllers/Studentfee.php
  mks/application/models/Studentfeemaster_model.php
  mks/  DB: student_fees_master · student_fees_deposite · fee_groups_feetype ·
           fees_discounts · student_fees_discounts
"""

from decimal import Decimal

import pytest

from apps.billing.models import Invoice, InvoiceStatus, Payment, PaymentAllocation
from apps.billing.services import invoicing_service, payment_service


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_fees_are_defined_as_a_structure_of_types(structure, tuition, levy):
    """
    PRESERVE. Legacy modelled fees as fee_groups → fee_groups_feetype → feetype,
    i.e. a named bundle of typed charges with amounts. Same shape.
    """
    names = {line.fee_type.name for line in structure.lines.all()}
    assert names == {"Tuition", "Development Levy"}
    assert structure.total == Decimal("350.0000")


@pytest.mark.django_db
def test_parity_a_fee_is_assigned_to_a_learners_enrolment(invoice, enrolment):
    """
    PRESERVE. Legacy `student_fees_master` linked a fee group to a
    `student_session_id` — the enrolment. Same grain.
    """
    assert invoice.enrolment == enrolment


@pytest.mark.django_db
def test_parity_partial_payments_are_supported(invoice, learner, seeded):
    """
    PRESERVE. Legacy allowed several payments against one fee (that is what the
    inv_no keys inside the JSON blob were). The capability is kept; the storage
    is not.
    """
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("100"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("100")}],
    )
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("150"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("150")}],
    )
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("250.0000")
    assert invoice.status == InvoiceStatus.PART_PAID


@pytest.mark.django_db
def test_parity_discounts_and_receipts_exist(invoice, fixed_discount, learner, seeded):
    """PRESERVE. Legacy had fee discounts and printed receipts. Both kept."""
    invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("50"))
    assert payment_service.receipt(payment)["number"] == payment.number


# =============================================================== DEPRECATE


@pytest.mark.django_db
def test_parity_payments_are_rows_not_a_json_blob(learner, invoice, seeded):
    """
    DEPRECATE — BR-BIL-001. ★ The defect that shaped this entire module.

    Legacy `Studentfeemaster_model::fee_deposit()` did:
        $a = json_decode($row->amount_detail, true);
        $inv_no = max(array_keys($a)) + 1;
        $a[$inv_no] = $data['amount_detail'];
        $this->db->update('student_fees_deposite', $data);

    A read-modify-write on a TEXT column with no row lock. Consequences:
      * no SUM() — every total was computed in PHP, or inside a view file
      * two concurrent payments computed the same inv_no; one overwrote the other
      * a payment could not be indexed, joined or constrained
    """
    from django.db.models import Sum

    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("120"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("120")}],
    )
    # The thing legacy could not do at all:
    total = PaymentAllocation.objects.filter(invoice=invoice).aggregate(
        t=Sum("amount")
    )["t"]
    assert total == Decimal("120.0000")


@pytest.mark.django_db
def test_parity_receipt_numbers_cannot_collide(learner, seeded):
    """
    DEPRECATE — BR-BIL-002. ★

    Legacy: `"REC" . sprintf('%04s', COUNT(*) + 1)`. A COUNT, not a MAX — so
    deleting any deposit row made the very next receipt collide with an existing
    one, and two concurrent payments produced the same number.
    """
    numbers = set()
    for _ in range(5):
        numbers.add(payment_service.receive_payment(
            learner=learner, amount=Decimal("10")
        ).number)
    assert len(numbers) == 5
    assert Payment.objects.count() == 5


@pytest.mark.django_db
def test_parity_outstanding_report_counts_payments(invoice, learner, seeded):
    """
    DEPRECATE — BR-BIL-004. ★ A live production defect.

    Legacy `Studentfeemaster_model::get_outstanding_fees()` did:
        $amount_detail = json_decode($row['amount_detail'], true);
        $paid_amount = isset($amount_detail['amount']) ? ... : 0;

    but `fee_deposit()` nests payments under inv_no keys — {"1": {...}} — so
    `$amount_detail['amount']` was never set, paid was ALWAYS 0, and the BI
    outstanding-fees dashboard showed every learner owing the full fee no matter
    what they had paid.
    """
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("350"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("350")}],
    )
    rows = invoicing_service.outstanding_report(term=invoice.term)
    # Fully paid, so it must not appear at all.
    assert rows == []


@pytest.mark.django_db
def test_parity_discounts_are_actually_applied(invoice, fixed_discount):
    """
    DEPRECATE — BR-BIL-006.

    Legacy `Studentfee::addstudentfee()` passed an UNDEFINED
    `$student_fees_discount_id` to `fee_deposit()`, so the branch that set
    `student_fees_discounts.status = 'applied'` never ran — discounts were
    assigned but never took effect.
    """
    before = invoice.total
    invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    invoice.refresh_from_db()
    assert invoice.total == before - Decimal("50.0000")
    assert invoice.discounts.count() == 1


@pytest.mark.django_db
def test_parity_the_collector_is_recorded(learner, seeded):
    """
    DEPRECATE — BR-BIL-005. Legacy appended an undefined `$collected_by` to the
    payment description, so the collector's identity was lost from every receipt.
    """
    from apps.accounts.models import User

    cashier = User.objects.create_user(username="till", password="x")
    payment = payment_service.receive_payment(
        learner=learner, amount=Decimal("25"), user=cashier
    )
    assert payment.received_by == cashier


@pytest.mark.django_db
def test_parity_money_is_decimal_throughout(invoice, learner, seeded):
    """
    DEPRECATE — BR-BIL-009. Legacy `student_fees_master.amount` was float(10,2)
    while the `fee_groups_feetype.amount` it derived from was decimal(10,2) —
    two money types in one chain.
    """
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("0.0001"))
    assert isinstance(invoice.total, Decimal)
    assert payment.amount == Decimal("0.0001")


@pytest.mark.django_db
def test_parity_no_string_pseudo_foreign_keys(invoice, fixed_discount):
    """
    DEPRECATE. Because payments were not rows, legacy
    `student_fees_discounts.payment_id` was a varchar(50) holding
    "{deposit_id}/{inv_no}" — a string-encoded pointer INTO the JSON blob, the
    only way to reference something that had no row of its own.

    Every link here is a real foreign key.
    """
    from apps.billing.models import InvoiceDiscount

    invoicing_service.apply_discount(invoice=invoice, discount=fixed_discount)
    applied = InvoiceDiscount.objects.get(invoice=invoice)

    assert PaymentAllocation._meta.get_field("invoice").is_relation
    assert PaymentAllocation._meta.get_field("payment").is_relation
    assert InvoiceDiscount._meta.get_field("discount").is_relation
    assert isinstance(applied.discount_id, int)


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_billing_is_term_scoped(invoice, term1):
    """
    IMPROVE — BR-BIL-011, per owner decision OQ-2. Legacy scoped fees to the
    academic YEAR (`fee_session_groups.session_id`); the school bills per term.
    """
    assert invoice.term == term1
    assert invoice.academic_year == term1.year


@pytest.mark.django_db
def test_parity_allocation_is_bounded_on_both_sides(invoice, learner, seeded):
    """
    IMPROVE — BR-BIL-012/013. Legacy validated neither: `addstudentfee()` wrote
    whatever amount was posted into the blob, so a fee could be overpaid into a
    negative balance and nothing noticed.
    """
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("500"))
    with pytest.raises(invoicing_service.BillingError):
        payment_service.allocate(
            payment=payment, invoice_id=invoice.pk, amount=Decimal("400")
        )


@pytest.mark.django_db
def test_parity_unallocated_credit_is_representable(learner, seeded):
    """
    IMPROVE. Legacy had no concept of money on account — a payment existed only
    inside one fee's blob, so it necessarily belonged to exactly one fee.
    """
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("200"))
    assert payment.unallocated == Decimal("200.0000")


@pytest.mark.django_db
def test_parity_invoice_status_is_derived(invoice, learner, seeded):
    """
    IMPROVE — BR-BIL-019. Legacy had no invoice status; "paid" was whatever a
    report happened to compute — and that computation was the broken one.
    """
    assert invoice.status == InvoiceStatus.ISSUED
    payment_service.receive_payment(
        learner=learner,
        amount=Decimal("350"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("350")}],
    )
    invoice.refresh_from_db()
    assert invoice.status == InvoiceStatus.PAID


@pytest.mark.django_db
def test_parity_financial_records_are_never_hard_deleted(invoice, learner, seeded):
    """
    IMPROVE. Legacy deletes were hard DELETEs with no foreign keys — and the
    receipt-numbering scheme actively depended on the row count, so a delete
    corrupted future numbering too.
    """
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("10"))
    payment.delete()
    assert Payment.all_objects.filter(pk=payment.pk).exists()
