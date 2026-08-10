"""Billing API: invoicing, payments, allocation, reports, permissions."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.billing.models import Invoice, Payment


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
