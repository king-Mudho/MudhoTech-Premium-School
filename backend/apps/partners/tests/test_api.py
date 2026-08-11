"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------------ partners


def test_create_a_partner(accountant_client):
    r = accountant_client.post(
        reverse("v1:partners:partner-list"),
        {"name": "Dube Supplies", "is_supplier": True},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["code"].startswith("P")


def test_a_partner_must_have_a_role(accountant_client):
    r = accountant_client.post(
        reverse("v1:partners:partner-list"),
        {"name": "Neither", "is_customer": False, "is_supplier": False},
        format="json",
    )
    assert r.status_code == 400


def test_a_partner_with_history_cannot_be_deleted(
    accountant_client, customer, sales_invoice
):
    r = accountant_client.delete(
        reverse("v1:partners:partner-detail", args=[customer.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "partner_has_history"


def test_a_partner_without_history_can_be_deleted(accountant_client, customer):
    r = accountant_client.delete(
        reverse("v1:partners:partner-detail", args=[customer.pk])
    )
    assert r.status_code == 204


# ------------------------------------------------------------- line preview


def test_the_line_preview_is_computed_server_side(accountant_client, chart):
    """
    ★ The browser never does this arithmetic. Legacy did it twice in PHP and got
    it wrong both times.
    """
    r = accountant_client.post(
        reverse("v1:partners:line-preview"),
        {"quantity": "10", "unit_price": "100", "discount_percent": "10"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["gross"] == "1000.0000"
    assert r.data["discount_amount"] == "100.0000"
    assert r.data["line_total"] == "900.0000"
    assert isinstance(r.data["line_total"], str), "API_CONVENTIONS §8"


def test_the_line_preview_rejects_a_bad_discount(accountant_client, chart):
    r = accountant_client.post(
        reverse("v1:partners:line-preview"),
        {"quantity": "1", "unit_price": "10", "discount_percent": "150"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "discount_out_of_range"


# ------------------------------------------------------------------ invoices


def test_create_an_invoice_through_the_api(accountant_client, customer):
    r = accountant_client.post(
        reverse("v1:partners:invoice-list"),
        {
            "partner": customer.pk,
            "kind": "sales",
            "invoice_date": "2026-03-01",
            "lines": [
                {
                    "description": "Textbooks",
                    "quantity": "10",
                    "unit_price": "100",
                    "discount_percent": "10",
                }
            ],
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["number"].startswith("SIN")
    assert r.data["total"] == "900.0000"
    assert r.data["status"] == "issued"
    assert len(r.data["lines"]) == 1
    assert r.data["journal_entry_number"] is not None


def test_an_invoice_with_no_lines_is_rejected(accountant_client, customer):
    r = accountant_client.post(
        reverse("v1:partners:invoice-list"),
        {
            "partner": customer.pk,
            "kind": "sales",
            "invoice_date": "2026-03-01",
            "lines": [],
        },
        format="json",
    )
    assert r.status_code == 400


def test_invoicing_a_supplier_as_a_customer_is_a_409(accountant_client, supplier):
    r = accountant_client.post(
        reverse("v1:partners:invoice-list"),
        {
            "partner": supplier.pk,
            "kind": "sales",
            "invoice_date": "2026-03-01",
            "lines": [{"description": "X", "quantity": "1", "unit_price": "10"}],
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "not_a_customer"


def test_invoices_cannot_be_edited(accountant_client, sales_invoice):
    url = reverse("v1:partners:invoice-detail", args=[sales_invoice.pk])
    assert accountant_client.patch(url, {"total": "1"}, format="json").status_code == 405


def test_issue_a_draft_through_the_api(accountant_client, customer):
    created = accountant_client.post(
        reverse("v1:partners:invoice-list"),
        {
            "partner": customer.pk,
            "kind": "sales",
            "invoice_date": "2026-03-01",
            "issue": False,
            "lines": [{"description": "X", "quantity": "1", "unit_price": "100"}],
        },
        format="json",
    )
    assert created.data["status"] == "draft"
    r = accountant_client.post(
        reverse("v1:partners:invoice-issue", args=[created.data["id"]])
    )
    assert r.status_code == 200 and r.data["status"] == "issued"


def test_cancel_an_invoice(accountant_client, sales_invoice):
    r = accountant_client.post(
        reverse("v1:partners:invoice-cancel", args=[sales_invoice.pk])
    )
    assert r.status_code == 200 and r.data["status"] == "cancelled"


# --------------------------------------------------------------- settlements


def test_record_a_receipt(accountant_client, customer, sales_invoice):
    r = accountant_client.post(
        reverse("v1:partners:settlement-list"),
        {
            "partner": customer.pk,
            "kind": "receipt",
            "amount": "900",
            "settled_on": "2026-03-10",
            "allocations": [{"invoice": sales_invoice.pk, "amount": "900"}],
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["number"].startswith("CRC")
    assert r.data["unallocated"] == "0.0000"


def test_over_allocating_is_a_409(accountant_client, customer, sales_invoice):
    r = accountant_client.post(
        reverse("v1:partners:settlement-list"),
        {
            "partner": customer.pk,
            "kind": "receipt",
            "amount": "100",
            "settled_on": "2026-03-10",
            "allocations": [{"invoice": sales_invoice.pk, "amount": "500"}],
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "exceeds_settlement"


def test_auto_allocate_through_the_api(accountant_client, customer, sales_invoice):
    r = accountant_client.post(
        reverse("v1:partners:settlement-list"),
        {
            "partner": customer.pk,
            "kind": "receipt",
            "amount": "900",
            "settled_on": "2026-03-10",
            "auto_allocate": True,
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["allocated"] == "900.0000"


def test_a_settlement_advice(accountant_client, customer, sales_invoice):
    created = accountant_client.post(
        reverse("v1:partners:settlement-list"),
        {
            "partner": customer.pk,
            "kind": "receipt",
            "amount": "900",
            "settled_on": "2026-03-10",
            "allocations": [{"invoice": sales_invoice.pk, "amount": "900"}],
        },
        format="json",
    )
    r = accountant_client.get(
        reverse("v1:partners:settlement-advice", args=[created.data["id"]])
    )
    assert r.status_code == 200
    assert r.data["amount"] == "900.0000"
    assert r.data["allocations"][0]["invoice"] == sales_invoice.number


# ------------------------------------------------------------------- reports


def test_a_combined_statement(accountant_client, both, chart, period):
    from apps.partners.services import invoicing_service

    invoicing_service.create_invoice(
        partner=both, kind="sales", invoice_date=date(2026, 3, 1),
        lines=[{"description": "Sold", "quantity": 1, "unit_price": 500}],
    )
    invoicing_service.create_invoice(
        partner=both, kind="purchase", invoice_date=date(2026, 3, 5),
        lines=[{"description": "Bought", "quantity": 1, "unit_price": 200}],
    )
    r = accountant_client.get(
        reverse("v1:partners:partner-statement", args=[both.pk])
    )
    assert r.status_code == 200
    assert r.data["closing_balance"] == "300.0000"
    assert len(r.data["rows"]) == 2


def test_statement_csv_export(accountant_client, customer, sales_invoice):
    r = accountant_client.get(
        reverse("v1:partners:partner-statement", args=[customer.pk]),
        {"export": "csv"},
    )
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"


def test_outstanding_report(accountant_client, sales_invoice, purchase_invoice):
    r = accountant_client.get(
        reverse("v1:partners:outstanding"), {"as_of": "2026-04-15"}
    )
    assert r.status_code == 200
    assert len(r.data["rows"]) == 2
    assert r.data["total"] == "1900.0000"


def test_outstanding_filtered_by_direction(
    accountant_client, sales_invoice, purchase_invoice
):
    r = accountant_client.get(
        reverse("v1:partners:outstanding"), {"kind": "purchase", "as_of": "2026-04-15"}
    )
    assert len(r.data["rows"]) == 1
    assert r.data["rows"][0]["kind"] == "purchase"


def test_outstanding_rejects_a_bad_kind(accountant_client, chart):
    r = accountant_client.get(reverse("v1:partners:outstanding"), {"kind": "nonsense"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_kind"


def test_outstanding_csv_export(accountant_client, sales_invoice):
    r = accountant_client.get(reverse("v1:partners:outstanding"), {"export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


# --------------------------------------------------------------- permissions


def test_a_teacher_sees_no_partner_data(teacher_client, customer, sales_invoice):
    """
    MKS gated every customer and supplier screen on `hasPrivilege('class', …)` —
    the Academics class permission — and `Customer::edit()` and
    `Supplier::edit()` had **no gate at all**.
    """
    for name in ["partner-list", "invoice-list", "settlement-list"]:
        assert teacher_client.get(reverse(f"v1:partners:{name}")).status_code == 403
    assert teacher_client.get(reverse("v1:partners:outstanding")).status_code == 403


def test_an_accountant_can_cancel_an_invoice(accountant_client, sales_invoice):
    """Cancelling reverses a ledger posting, so it is an `approve` action."""
    assert accountant_client.post(
        reverse("v1:partners:invoice-cancel", args=[sales_invoice.pk])
    ).status_code == 200
