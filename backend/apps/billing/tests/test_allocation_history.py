"""Allocation event history uses synthetic receipts and never backfills history."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.billing.models import Payment, PaymentAllocation, PaymentAllocationEvent
from apps.billing.services import payment_service

pytestmark = pytest.mark.django_db


def test_allocation_changes_require_reasons_and_preserve_history(admin_client, invoice, learner):
    user = admin_client.handler._force_user
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("25"))
    created = admin_client.post(reverse("v1:billing:allocation-list"),
        {"payment": payment.pk, "invoice": invoice.pk, "amount": "20", "reason": "Apply term fees"}, format="json")
    assert created.status_code == 201
    detail = reverse("v1:billing:allocation-detail", args=[created.data["id"]])
    assert admin_client.patch(detail, {"amount": "10"}, format="json").status_code == 409
    assert admin_client.delete(detail).status_code == 400
    missing_revision = admin_client.patch(detail, {"amount": "10", "reason": "Correction"}, format="json")
    assert missing_revision.status_code == 409 and missing_revision.data["error"]["code"] == "allocation_revision_required"
    assert admin_client.delete(detail, {"reason": "Reversal"}, format="json").status_code == 400
    assert PaymentAllocationEvent.objects.filter(payment=payment).count() == 1
    assert admin_client.patch(detail, {"amount": "20", "reason": "No change", "expected_revision": created.data["revision"]}, format="json").status_code == 200
    assert PaymentAllocationEvent.objects.filter(payment=payment).count() == 1
    changed = admin_client.patch(detail, {"amount": "10", "reason": "Correct allocation", "expected_revision": created.data["revision"]}, format="json")
    assert changed.status_code == 200
    stale = admin_client.patch(detail, {"amount": "5", "reason": "Stale editor", "expected_revision": created.data["revision"]}, format="json")
    assert stale.status_code == 409 and stale.data["error"]["code"] == "allocation_changed"
    stale_reverse = admin_client.delete(detail, {"reason": "Stale reversal", "expected_revision": created.data["revision"]}, format="json")
    assert stale_reverse.status_code == 409 and stale_reverse.data["error"]["code"] == "allocation_changed"
    reversed_response = admin_client.delete(detail, {"reason": "Move to the correct invoice", "expected_revision": changed.data["revision"]}, format="json")
    assert reversed_response.status_code == 204
    events = list(PaymentAllocationEvent.objects.filter(payment=payment).order_by("id"))
    assert [event.action for event in events] == ["created", "changed", "reversed"]
    assert [(event.amount_before, event.amount_after) for event in events] == [
        (None, Decimal("20")), (Decimal("20"), Decimal("10")), (Decimal("10"), None)]
    assert [(event.revision_before, event.revision_after) for event in events] == [(None, 1), (1, 2), (2, None)]
    assert events[0].reason == "Apply term fees" and events[1].reason == "Correct allocation" and events[2].reason == "Move to the correct invoice"
    assert all(event.actor_id == user.pk for event in events)
    assert all(event.actor_id_snapshot == user.pk and event.actor_username_snapshot == user.username for event in events)
    assert not PaymentAllocation.objects.filter(pk=created.data["id"]).exists()
    assert admin_client.delete(reverse("v1:billing:payment-detail", args=[payment.pk])).status_code == 409
    assert Payment.objects.filter(pk=payment.pk).exists()
    previous_username = user.username
    user.username = "synthetic_renamed_finance_user"
    user.save(update_fields=["username"])
    history = admin_client.get(reverse("v1:billing:allocation-history"), {"search": payment.number})
    assert history.status_code == 200 and history.data["count"] == 3
    assert history.data["results"][0]["reason"] == "Move to the correct invoice"
    assert history.data["results"][0]["actor"] == previous_username


def test_history_is_permission_scoped_and_read_only(admin_client, cashier_client, teacher_client):
    url = reverse("v1:billing:allocation-history")
    assert admin_client.get(url).status_code == 200
    assert cashier_client.get(url).status_code == 403
    assert teacher_client.get(url).status_code == 403
    assert admin_client.post(url, {}, format="json").status_code == 405


def test_event_failure_rolls_back_the_allocation_and_invoice(invoice, learner, monkeypatch):
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("25"))
    def fail(**kwargs):
        raise RuntimeError("synthetic event storage failure")
    monkeypatch.setattr(PaymentAllocationEvent.objects, "create", fail)
    with pytest.raises(RuntimeError, match="synthetic event"):
        payment_service.allocate(payment=payment, invoice_id=invoice.pk, amount=Decimal("20"))
    assert not PaymentAllocation.objects.filter(payment=payment).exists()
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("0")


@pytest.mark.parametrize("operation", ["change", "reverse"])
def test_event_failure_rolls_back_existing_allocation_change(invoice, learner, monkeypatch, operation):
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("25"),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("10")}])
    allocation = payment.allocations.get()
    def fail(**kwargs):
        raise RuntimeError("synthetic event storage failure")
    monkeypatch.setattr(PaymentAllocationEvent.objects, "create", fail)
    with pytest.raises(RuntimeError, match="synthetic event"):
        if operation == "change":
            payment_service.change_allocation_amount(allocation=allocation, amount=Decimal("15"))
        else:
            payment_service.reverse_allocation(allocation=allocation)
    current = PaymentAllocation.objects.get(pk=allocation.pk)
    assert current.amount == Decimal("10") and current.revision == allocation.revision
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("10")
    assert PaymentAllocationEvent.objects.filter(payment=payment).count() == 1


def test_legacy_allocation_does_not_gain_fabricated_history(invoice, learner):
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("25"))
    allocation = PaymentAllocation.objects.create(payment=payment, invoice=invoice, amount=Decimal("10"))
    assert not PaymentAllocationEvent.objects.filter(payment=payment).exists()
    payment_service.change_allocation_amount(allocation=allocation, amount=Decimal("12"))
    event = PaymentAllocationEvent.objects.get(payment=payment)
    assert event.action == "changed" and event.amount_before == Decimal("10") and event.amount_after == Decimal("12")


def test_event_amount_shape_is_constrained(invoice, learner):
    from django.db import IntegrityError, transaction

    payment = payment_service.receive_payment(learner=learner, amount=Decimal("25"))
    with pytest.raises(IntegrityError), transaction.atomic():
        PaymentAllocationEvent.objects.create(payment=payment, invoice=invoice, allocation_id_snapshot=1,
            action="reversed", amount_before=None, amount_after=Decimal("10"))
