"""Billing API: invoicing, payments, allocation, reports, permissions."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.billing.models import Invoice, Payment


@pytest.mark.django_db
def test_raise_one_learner_invoice_and_prevent_duplicates(admin_client, structure, enrolment):
    url = reverse("v1:billing:invoice-raise-for-learner")
    payload = {"structure": structure.pk, "enrolment": enrolment.pk}
    response = admin_client.post(url, payload, format="json")
    assert response.status_code == 201, response.data
    assert response.data["total"] == "350.0000"
    assert Invoice.objects.filter(enrolment=enrolment).count() == 1
    again = admin_client.post(url, payload, format="json")
    assert again.status_code == 409
    assert Invoice.objects.filter(enrolment=enrolment).count() == 1


@pytest.mark.django_db
def test_raise_one_invoice_requires_billing_permission(teacher_client, structure, enrolment):
    response = teacher_client.post(reverse("v1:billing:invoice-raise-for-learner"), {"structure": structure.pk, "enrolment": enrolment.pk}, format="json")
    assert response.status_code == 403
    assert not Invoice.objects.filter(enrolment=enrolment).exists()


@pytest.mark.django_db
def test_raise_one_invoice_rejects_inactive_enrolment_or_fee_structure(admin_client, structure, enrolment):
    url = reverse("v1:billing:invoice-raise-for-learner")
    payload = {"structure": structure.pk, "enrolment": enrolment.pk}
    enrolment.is_active = False
    enrolment.save(update_fields=["is_active"])
    assert admin_client.post(url, payload, format="json").status_code == 404
    enrolment.is_active = True
    enrolment.save(update_fields=["is_active"])
    structure.is_active = False
    structure.save(update_fields=["is_active"])
    assert admin_client.post(url, payload, format="json").status_code == 404
    assert not Invoice.objects.filter(enrolment=enrolment).exists()


@pytest.mark.django_db
def test_raise_invoices_for_a_class(admin_client, structure, grade4, enrolments):
    response = admin_client.post(
        reverse("v1:billing:invoice-raise-for-class"),
        {"structure": structure.id, "class_section": grade4.id},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["raised"] == 3
    assert Invoice.objects.count() == 3


@pytest.mark.django_db
def test_raising_twice_skips_existing(admin_client, structure, grade4, enrolments):
    url = reverse("v1:billing:invoice-raise-for-class")
    payload = {"structure": structure.id, "class_section": grade4.id}
    admin_client.post(url, payload, format="json")
    again = admin_client.post(url, payload, format="json")
    assert again.data["raised"] == 0
    assert again.data["skipped"] == 3


@pytest.mark.django_db
def test_invoice_totals_are_strings(admin_client, invoice):
    """Money crosses the wire as a string, never a JSON float."""
    import json

    response = admin_client.get(
        reverse("v1:billing:invoice-detail", args=[invoice.id])
    )
    payload = json.loads(response.content)
    assert isinstance(payload["total"], str)
    assert isinstance(payload["balance"], str)
    assert payload["total"] == "350.0000"


@pytest.mark.django_db
def test_receive_payment_with_allocation(admin_client, invoice, learner):
    response = admin_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.id,
            "amount": "200.00",
            "method": "cash",
            "allocations": [{"invoice": invoice.id, "amount": "200.00"}],
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["number"].startswith("REC")
    assert response.data["allocated"] == "200.0000"

    invoice.refresh_from_db()
    assert invoice.balance == Decimal("150.0000")


@pytest.mark.django_db
def test_receive_payment_records_the_cashier(cashier_client, invoice, learner):
    """BR-BIL-005 through the API."""
    response = cashier_client.post(
        reverse("v1:billing:payment-list"),
        {"learner": learner.id, "amount": "50.00"},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["received_by_name"] is not None


@pytest.mark.django_db
def test_over_allocation_returns_409(admin_client, invoice, learner):
    response = admin_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.id,
            "amount": "500.00",
            "allocations": [{"invoice": invoice.id, "amount": "400.00"}],
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "exceeds_invoice_balance"


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [
    {"invoice": "not-an-invoice", "amount": "10"},
    {"invoice": 1, "amount": "not-a-number"},
    {"invoice": 1, "amount": "NaN"},
    {"invoice": 1, "amount": "Infinity"},
    {"invoice": 1, "amount": "1.00001"},
    {"invoice": 1},
])
def test_allocate_rejects_invalid_input_without_changing_money(admin_client, invoice, learner, payload):
    from apps.billing.services.payment_service import receive_payment

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    response = admin_client.post(reverse("v1:billing:payment-allocate", args=[payment.pk]), payload, format="json")
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert payment.unallocated == Decimal("25")
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("0")


@pytest.mark.django_db
def test_allocate_accepts_valid_input(admin_client, invoice, learner):
    from apps.billing.services.payment_service import receive_payment

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    response = admin_client.post(reverse("v1:billing:payment-allocate", args=[payment.pk]),
                                 {"invoice": invoice.pk, "amount": "20.00"}, format="json")
    assert response.status_code == 200
    assert payment.unallocated == Decimal("5")
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("20")


@pytest.mark.django_db
def test_allocation_endpoint_enforces_balances_and_recalculates_invoice(admin_client, teacher_client, invoice, learner):
    from apps.billing.services.payment_service import receive_payment

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    url = reverse("v1:billing:allocation-list")
    assert teacher_client.post(url, {"payment": payment.pk, "invoice": invoice.pk, "amount": "10"}, format="json").status_code == 403
    excessive = admin_client.post(url, {"payment": payment.pk, "invoice": invoice.pk, "amount": "26"}, format="json")
    assert excessive.status_code == 409 and excessive.data["error"]["code"] == "exceeds_payment"
    created = admin_client.post(url, {"payment": payment.pk, "invoice": invoice.pk, "amount": "20"}, format="json")
    assert created.status_code == 201
    duplicate = admin_client.post(url, {"payment": payment.pk, "invoice": invoice.pk, "amount": "1"}, format="json")
    assert duplicate.status_code in (400, 409)
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("20") and invoice.status == "part_paid"
    detail = reverse("v1:billing:allocation-detail", args=[created.data["id"]])
    assert admin_client.patch(detail, {"amount": "26", "reason": "Synthetic correction", "expected_revision": created.data["revision"]}, format="json").status_code == 409
    updated = admin_client.patch(detail, {"amount": "10", "reason": "Synthetic correction", "expected_revision": created.data["revision"]}, format="json")
    assert updated.status_code == 200
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("10") and payment.unallocated == Decimal("15")
    assert admin_client.delete(detail, {"reason": "Synthetic reversal", "expected_revision": updated.data["revision"]}, format="json").status_code == 204
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("0") and invoice.status == "issued"


@pytest.mark.django_db
def test_allocation_endpoint_rejects_another_learners_invoice_and_reassignment(admin_client, invoice, learners):
    from apps.billing.services.payment_service import receive_payment

    other_payment = receive_payment(learner=learners[1], amount=Decimal("25"))
    payload = {"payment": other_payment.pk, "invoice": invoice.pk, "amount": "10"}
    response = admin_client.post(reverse("v1:billing:allocation-list"), payload, format="json")
    assert response.status_code == 409 and response.data["error"]["code"] == "learner_mismatch"
    payment = receive_payment(learner=learners[0], amount=Decimal("25"))
    created = admin_client.post(reverse("v1:billing:allocation-list"), {**payload, "payment": payment.pk}, format="json")
    assert created.status_code == 201
    detail = reverse("v1:billing:allocation-detail", args=[created.data["id"]])
    changed = admin_client.patch(detail, {"payment": other_payment.pk}, format="json")
    assert changed.status_code == 409 and changed.data["error"]["code"] == "allocation_reassignment"
    assert payment.unallocated == Decimal("15") and other_payment.unallocated == Decimal("25")


@pytest.mark.django_db
def test_allocation_edit_cannot_exceed_invoice_balance(admin_client, invoice, learner):
    from apps.billing.services.payment_service import receive_payment

    payment = receive_payment(learner=learner, amount=Decimal("500"))
    created = admin_client.post(reverse("v1:billing:allocation-list"),
        {"payment": payment.pk, "invoice": invoice.pk, "amount": "100"}, format="json")
    assert created.status_code == 201
    response = admin_client.patch(reverse("v1:billing:allocation-detail", args=[created.data["id"]]),
                                  {"amount": "351", "reason": "Synthetic correction", "expected_revision": created.data["revision"]}, format="json")
    assert response.status_code == 409
    assert response.data["error"]["code"] == "exceeds_invoice_balance"
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("100") and payment.unallocated == Decimal("400")


@pytest.mark.django_db
def test_zero_payment_is_rejected(admin_client, learner):
    response = admin_client.post(
        reverse("v1:billing:payment-list"),
        {"learner": learner.id, "amount": "0"},
        format="json",
    )
    assert response.status_code == 400
    assert "amount" in response.data["error"]["details"]


@pytest.mark.django_db
def test_auto_allocate_flag(admin_client, invoice, learner):
    response = admin_client.post(
        reverse("v1:billing:payment-list"),
        {"learner": learner.id, "amount": "350.00", "auto_allocate": True},
        format="json",
    )
    assert response.status_code == 201
    invoice.refresh_from_db()
    assert invoice.balance == Decimal("0.0000")


@pytest.mark.django_db
def test_auto_allocation_failure_rolls_back_new_receipt(admin_client, invoice, learner, monkeypatch, django_capture_on_commit_callbacks):
    from django.db import transaction
    from apps.billing.services import payment_service
    from apps.billing.services.invoicing_service import BillingError
    from apps.messaging.services import notification_service

    notifications = []
    def queue_synthetic_notification(**kwargs):
        transaction.on_commit(lambda: notifications.append("sent"))
    def fail_after_receipt(**kwargs):
        assert Payment.objects.filter(learner=learner).exists()
        raise BillingError("synthetic_allocation_failure", "Synthetic allocation failure")
    monkeypatch.setattr(notification_service, "fee_payment_received", queue_synthetic_notification)
    monkeypatch.setattr(payment_service, "auto_allocate", fail_after_receipt)
    with django_capture_on_commit_callbacks(execute=True):
        response = admin_client.post(reverse("v1:billing:payment-list"),
                                     {"learner": learner.pk, "amount": "25", "auto_allocate": True}, format="json")
    assert response.status_code == 409
    assert response.data["error"]["code"] == "synthetic_allocation_failure"
    assert not Payment.objects.filter(learner=learner).exists()
    assert notifications == []
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("0")


@pytest.mark.django_db
def test_allocations_and_auto_allocate_are_mutually_exclusive(
    admin_client, invoice, learner
):
    response = admin_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.id,
            "amount": "100.00",
            "auto_allocate": True,
            "allocations": [{"invoice": invoice.id, "amount": "100.00"}],
        },
        format="json",
    )
    assert response.status_code == 400


@pytest.mark.django_db
def test_apply_discount_endpoint(admin_client, invoice, fixed_discount):
    response = admin_client.post(
        reverse("v1:billing:invoice-apply-discount", args=[invoice.id]),
        {"discount": fixed_discount.id},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["discount_total"] == "50.0000"
    assert response.data["total"] == "300.0000"


@pytest.mark.django_db
def test_cancel_invoice_with_payments_returns_409(admin_client, invoice, learner):
    admin_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.id,
            "amount": "100.00",
            "allocations": [{"invoice": invoice.id, "amount": "100.00"}],
        },
        format="json",
    )
    response = admin_client.post(
        reverse("v1:billing:invoice-cancel", args=[invoice.id])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "invoice_has_payments"


@pytest.mark.django_db
def test_receipt_endpoint(admin_client, invoice, learner):
    import json

    created = admin_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.id,
            "amount": "350.00",
            "allocations": [{"invoice": invoice.id, "amount": "350.00"}],
        },
        format="json",
    )
    response = admin_client.get(
        reverse("v1:billing:payment-receipt", args=[created.data["id"]])
    )
    assert response.status_code == 200
    payload = json.loads(response.content)
    assert payload["amount"] == "350.0000"
    assert isinstance(payload["allocations"][0]["amount"], str)


@pytest.mark.django_db
def test_statement_endpoint(admin_client, invoice, learner):
    import json

    admin_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.id,
            "amount": "150.00",
            "allocations": [{"invoice": invoice.id, "amount": "150.00"}],
        },
        format="json",
    )
    response = admin_client.get(
        reverse("v1:billing:statement"), {"learner": learner.id}
    )
    assert response.status_code == 200
    payload = json.loads(response.content)
    assert payload["total_billed"] == "350.0000"
    assert payload["total_paid"] == "150.0000"
    assert payload["balance"] == "200.0000"


@pytest.mark.django_db
def test_outstanding_report_and_csv(admin_client, structure, grade4, enrolments, term1):
    admin_client.post(
        reverse("v1:billing:invoice-raise-for-class"),
        {"structure": structure.id, "class_section": grade4.id},
        format="json",
    )

    json_response = admin_client.get(
        reverse("v1:billing:outstanding"), {"term": term1.id}
    )
    assert json_response.status_code == 200
    assert len(json_response.data) == 3

    csv_response = admin_client.get(
        reverse("v1:billing:outstanding"), {"term": term1.id, "export": "csv"}
    )
    assert csv_response.status_code == 200
    assert csv_response["Content-Type"] == "text/csv"
    assert "Balance" in csv_response.content.decode()


@pytest.mark.django_db
def test_payment_delete_is_soft(admin_client, learner, seeded):
    created = admin_client.post(
        reverse("v1:billing:payment-list"),
        {"learner": learner.id, "amount": "10.00"},
        format="json",
    )
    response = admin_client.delete(
        reverse("v1:billing:payment-detail", args=[created.data["id"]])
    )
    assert response.status_code == 204
    assert not Payment.objects.filter(pk=created.data["id"]).exists()
    assert Payment.all_objects.filter(pk=created.data["id"]).exists()


@pytest.mark.django_db
def test_lists_are_paginated(admin_client, invoice):
    for url in ("v1:billing:invoice-list", "v1:billing:payment-list"):
        response = admin_client.get(reverse(url))
        assert response.status_code == 200
        for key in ("count", "page", "page_size", "total_pages", "results"):
            assert key in response.data


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_cashier_can_receive_a_payment(cashier_client, invoice, learner):
    """
    BR-BIL-007. Legacy's `addstudentfee()` — the method that recorded money —
    had NO permission check at all. This one is gated like any other write.
    """
    response = cashier_client.post(
        reverse("v1:billing:payment-list"),
        {"learner": learner.id, "amount": "100.00"},
        format="json",
    )
    assert response.status_code == 201


@pytest.mark.django_db
def test_cashier_cannot_apply_a_discount(cashier_client, invoice, fixed_discount):
    """Discounting is approval-grade, and a cashier does not hold it."""
    response = cashier_client.post(
        reverse("v1:billing:invoice-apply-discount", args=[invoice.id]),
        {"discount": fixed_discount.id},
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_teacher_cannot_touch_billing(teacher_client, invoice, learner):
    assert teacher_client.get(reverse("v1:billing:invoice-list")).status_code == 403
    assert (
        teacher_client.post(
            reverse("v1:billing:payment-list"),
            {"learner": learner.id, "amount": "10.00"},
            format="json",
        ).status_code
        == 403
    )


@pytest.mark.django_db
def test_anonymous_access_is_refused():
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:billing:invoice-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data
