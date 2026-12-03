"""Read-only review of synthetic historical receipt inconsistencies."""

from datetime import date
from decimal import Decimal

import pytest
from django.db.models import QuerySet
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import PermissionModule, Role, RolePermission, User
from apps.billing.models import Invoice, OnlinePaymentAttempt, Payment, PaymentAllocation
from apps.billing.services.payment_service import receive_payment
from apps.finance.models import FiscalPeriod, JournalEntry

pytestmark = pytest.mark.django_db


def test_review_flags_deleted_dependencies_without_modifying_them(admin_client, invoice, learner):
    payment = receive_payment(learner=learner, amount=Decimal("25"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("25")}])
    OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), status="posted",
                                        provider_reference="SYNTHETIC-REVIEW", payment=payment)
    period = FiscalPeriod.objects.create(name="Synthetic review period", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
    JournalEntry.objects.create(number="SYNTHETIC-REVIEW-JOURNAL", entry_date=date(2026, 2, 1),
        period=period, narration="Synthetic", reference=payment.number, source="billing_payment", status="posted")
    # Simulate an old inconsistent record, not an approved correction.
    QuerySet.update(Payment.all_objects.filter(pk=payment.pk), deleted_at=timezone.now())
    before = (PaymentAllocation.objects.count(), JournalEntry.objects.count(), OnlinePaymentAttempt.objects.count())
    response = admin_client.get(reverse("v1:billing:receipt-exceptions"))
    assert response.status_code == 200, response.data
    row = next(item for item in response.data["results"] if item["id"] == payment.pk)
    assert set(row["reasons"]) == {"deleted_with_allocations", "deleted_with_online_link", "deleted_with_matching_journal_reference"}
    assert Decimal(row["allocated_total"]) == Decimal("25")
    assert before == (PaymentAllocation.objects.count(), JournalEntry.objects.count(), OnlinePaymentAttempt.objects.count())
    assert Payment.all_objects.get(pk=payment.pk).deleted_at is not None


def test_review_detects_bad_allocations_and_excludes_clean_receipts(admin_client, invoice, learners):
    clean = receive_payment(learner=learners[0], amount=Decimal("10"))
    inconsistent = receive_payment(learner=learners[1], amount=Decimal("10"))
    PaymentAllocation.objects.create(payment=inconsistent, invoice=invoice, amount=Decimal("15"))
    response = admin_client.get(reverse("v1:billing:receipt-exceptions"))
    assert response.status_code == 200, response.data
    rows = {item["id"]: item for item in response.data["results"]}
    assert clean.pk not in rows
    assert {"receipt_overallocated", "allocation_learner_mismatch"} <= set(rows[inconsistent.pk]["reasons"])
    filtered = admin_client.get(reverse("v1:billing:receipt-exceptions"), {"search": inconsistent.number})
    assert [item["id"] for item in filtered.data["results"]] == [inconsistent.pk]


def test_review_requires_billing_and_journal_permissions(admin_client, cashier_client, teacher_client):
    url = reverse("v1:billing:receipt-exceptions")
    assert admin_client.get(url).status_code == 200
    assert cashier_client.get(url).status_code == 403
    assert teacher_client.get(url).status_code == 403
    assert APIClient().get(url).status_code in (401, 403)
    role = Role.objects.create(code="synthetic_billing_report_only", name="Synthetic report only")
    RolePermission.objects.create(role=role, module=PermissionModule.objects.get(code="billing.report"), can_view=True)
    user = User.objects.create_user(username="synthetic_report_only", password="synthetic")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)
    assert client.get(url).status_code == 403
    assert admin_client.post(url, {}, format="json").status_code == 405


@pytest.mark.parametrize("state", ["cancelled", "deleted"])
def test_review_flags_allocations_to_inactive_invoices(admin_client, invoice, learner, state):
    payment = receive_payment(learner=learner, amount=Decimal("10"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("10")}])
    # Simulate a historical inconsistency in the synthetic test database.
    if state == "cancelled":
        Invoice.all_objects.filter(pk=invoice.pk).update(status="cancelled")
    else:
        Invoice.all_objects.filter(pk=invoice.pk).update(deleted_at=timezone.now())
    response = admin_client.get(reverse("v1:billing:receipt-exceptions"))
    assert response.status_code == 200
    row = next(item for item in response.data["results"] if item["id"] == payment.pk)
    assert "allocation_to_cancelled_or_deleted_invoice" in row["reasons"]


def test_review_paginates_matching_receipts(admin_client, invoice, learners):
    for amount in ("10", "11"):
        payment = receive_payment(learner=learners[1], amount=Decimal(amount))
        PaymentAllocation.objects.create(payment=payment, invoice=invoice, amount=Decimal("1"))
    url = reverse("v1:billing:receipt-exceptions")
    first = admin_client.get(url, {"page_size": 1, "page": 1})
    second = admin_client.get(url, {"page_size": 1, "page": 2})
    assert first.status_code == second.status_code == 200
    assert first.data["count"] == 2 and first.data["total_pages"] == 2
    assert first.data["results"][0]["id"] != second.data["results"][0]["id"]
