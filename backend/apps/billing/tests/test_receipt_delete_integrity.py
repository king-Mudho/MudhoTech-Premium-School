"""Synthetic receipt deletion integrity checks; no school records are used."""
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.billing.models import Payment
from apps.billing.services.payment_service import receive_payment


@pytest.mark.django_db
@pytest.mark.parametrize("dependency", ["allocation", "online", "ledger"])
def test_direct_model_delete_refuses_accounted_receipts(dependency, invoice, learner):
    from datetime import date
    from apps.billing.models import OnlinePaymentAttempt
    from apps.billing.services.invoicing_service import BillingError
    from apps.finance.models import FiscalPeriod, JournalEntry

    allocations = [{"invoice": invoice.pk, "amount": Decimal("25")}] if dependency == "allocation" else None
    payment = receive_payment(learner=learner, amount=Decimal("25"), allocations=allocations)
    if dependency == "online":
        OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), status="posted",
                                            provider_reference="SYNTHETIC-ORM", payment=payment)
    if dependency == "ledger":
        period = FiscalPeriod.objects.create(name="Synthetic ORM period", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
        JournalEntry.objects.create(number="SYNTHETIC-ORM-JOURNAL", entry_date=date(2026, 2, 1),
            period=period, narration="Synthetic", reference=payment.number, source="billing_payment", status="posted")
    with pytest.raises(BillingError) as exc:
        payment.delete()
    assert exc.value.code == "payment_has_dependencies"
    assert Payment.objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
def test_direct_bulk_and_hard_deletion_are_disabled_but_unlinked_soft_delete_works(learner):
    from apps.billing.services.invoicing_service import BillingError

    payment = receive_payment(learner=learner, amount=Decimal("10"))
    for manager in (Payment.objects, Payment.all_objects, Payment._base_manager):
        with pytest.raises(BillingError, match="individually"):
            manager.filter(pk=payment.pk).delete()
        with pytest.raises(BillingError, match="financial history"):
            manager.filter(pk=payment.pk).hard_delete()
    with pytest.raises(BillingError, match="financial history"):
        payment.hard_delete()
    assert Payment.objects.filter(pk=payment.pk).exists()
    payment.delete()
    assert payment.deleted_at is not None
    assert not Payment.objects.filter(pk=payment.pk).exists()
    assert Payment.all_objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
def test_direct_receipt_updates_cannot_rewrite_financial_fields_or_delete_state(invoice, learners):
    from django.utils import timezone
    from apps.billing.services.invoicing_service import BillingError

    payment = receive_payment(learner=learners[0], amount=Decimal("25"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("20")}])
    for manager in (Payment.objects, Payment.all_objects, Payment._base_manager):
        with pytest.raises(BillingError) as exc:
            manager.filter(pk=payment.pk).update(amount=Decimal("30"))
        assert exc.value.code == "immutable_receipt"
        with pytest.raises(BillingError):
            manager.filter(pk=payment.pk).update(deleted_at=timezone.now())
    for field, value in (("amount", Decimal("30")), ("learner_id", learners[1].pk),
                         ("reference", "rewritten"), ("deleted_at", timezone.now())):
        candidate = Payment.objects.get(pk=payment.pk)
        setattr(candidate, field, value)
        with pytest.raises(BillingError) as exc:
            candidate.save()
        assert exc.value.code == "immutable_receipt"
    payment.note = "Reviewed"
    payment.save(update_fields=["note", "updated_at"])
    payment.refresh_from_db()
    assert payment.note == "Reviewed" and payment.amount == Decimal("25")
    assert Payment.objects.filter(pk=payment.pk).update(note="Reviewed again") == 1
    payment.refresh_from_db()
    assert payment.note == "Reviewed again"
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("20")


@pytest.mark.django_db
def test_empty_receipt_update_is_a_noop_but_matching_receipt_remains_protected(learner):
    from apps.billing.services.invoicing_service import BillingError

    payment = receive_payment(learner=learner, amount=Decimal("10"))
    assert Payment.all_objects.filter(pk=-1).update(created_by=None) == 0
    with pytest.raises(BillingError) as exc:
        Payment.all_objects.filter(pk=payment.pk).update(created_by=None)
    assert exc.value.code == "immutable_receipt"


@pytest.mark.django_db
def test_stale_full_receipt_save_cannot_overwrite_an_out_of_band_change(learner):
    from django.db.models import QuerySet
    from apps.billing.services.invoicing_service import BillingError

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    # Simulate an external database change to exercise stale-object handling.
    QuerySet.update(Payment.all_objects.filter(pk=payment.pk), amount=Decimal("30"))
    payment.note = "Stale note"
    with pytest.raises(BillingError) as exc:
        payment.save()
    assert exc.value.code == "immutable_receipt"
    current = Payment.all_objects.get(pk=payment.pk)
    assert current.amount == Decimal("30") and current.note != "Stale note"


@pytest.mark.django_db
def test_receipt_deletion_refuses_an_object_from_another_database(learner):
    from apps.billing.services.invoicing_service import BillingError
    from apps.billing.services.payment_service import delete_unlinked_payment

    payment = receive_payment(learner=learner, amount=Decimal("10"))
    payment._state.db = "synthetic_other"
    with pytest.raises(BillingError) as exc:
        payment.delete()
    assert exc.value.code == "unsupported_receipt_delete"
    with pytest.raises(BillingError) as exc:
        delete_unlinked_payment(payment=payment)
    assert exc.value.code == "unsupported_receipt_delete"
    assert Payment.objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
def test_allocation_reversal_conflict_is_reported(admin_client, invoice, learner, monkeypatch):
    from apps.billing.services.invoicing_service import BillingError
    from apps.billing import views

    payment = receive_payment(learner=learner, amount=Decimal("10"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("10")}])
    allocation = payment.allocations.get()
    def changed(**kwargs):
        raise BillingError("allocation_changed", "This allocation changed; refresh and try again.")
    monkeypatch.setattr(views.payment_service, "reverse_allocation", changed)
    response = admin_client.delete(reverse("v1:billing:allocation-detail", args=[allocation.pk]), {"reason": "Synthetic reversal", "expected_revision": allocation.revision}, format="json")
    assert response.status_code == 409
    assert response.data["error"]["code"] == "allocation_changed"
    assert payment.allocations.filter(pk=allocation.pk).exists()


@pytest.mark.django_db
def test_reversal_refuses_a_missing_invoice_without_removing_allocation(invoice, learner):
    from apps.billing.services.invoicing_service import BillingError
    from apps.billing.services.payment_service import reverse_allocation

    payment = receive_payment(learner=learner, amount=Decimal("10"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("10")}])
    allocation = payment.allocations.get()
    # Simulate an already-inconsistent historical invoice in synthetic data.
    invoice.delete()
    with pytest.raises(BillingError) as exc:
        reverse_allocation(allocation=allocation)
    assert exc.value.code == "invoice_not_found"
    assert payment.allocations.filter(pk=allocation.pk).exists()


@pytest.mark.django_db
def test_stale_allocation_edit_or_reversal_does_not_overwrite_new_amount(invoice, learner):
    from apps.billing.models import PaymentAllocation
    from apps.billing.services.invoicing_service import BillingError
    from apps.billing.services.payment_service import change_allocation_amount, reverse_allocation

    payment = receive_payment(learner=learner, amount=Decimal("20"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("10")}])
    current = payment.allocations.get()
    stale = PaymentAllocation.objects.get(pk=current.pk)
    change_allocation_amount(allocation=current, amount=Decimal("15"))
    with pytest.raises(BillingError) as edit:
        change_allocation_amount(allocation=stale, amount=Decimal("5"))
    with pytest.raises(BillingError) as reversal:
        reverse_allocation(allocation=stale)
    assert edit.value.code == reversal.value.code == "allocation_changed"
    assert PaymentAllocation.objects.get(pk=current.pk).amount == Decimal("15")
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("15")


@pytest.mark.django_db
def test_deleting_an_allocated_receipt_is_refused(admin_client, invoice, learner):
    payment = receive_payment(learner=learner, amount=Decimal("25"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("25")}])
    response = admin_client.delete(reverse("v1:billing:payment-detail", args=[payment.pk]))
    assert response.status_code == 409
    assert response.data["error"]["code"] == "payment_has_dependencies"
    assert Payment.objects.filter(pk=payment.pk).exists()
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("25")


@pytest.mark.django_db
def test_deleting_an_online_linked_receipt_is_refused(admin_client, learner):
    from apps.billing.models import OnlinePaymentAttempt

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), status="posted",
                                        provider_reference="SYNTHETIC-ONLINE", payment=payment)
    response = admin_client.delete(reverse("v1:billing:payment-detail", args=[payment.pk]))
    assert response.status_code == 409
    assert Payment.objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(("status", "source"), [("draft", "billing_payment"), ("posted", "billing_payment"),
                                               ("reversed", "billing_payment"), ("posted", "manual")])
def test_deleting_a_ledger_linked_receipt_is_refused(admin_client, learner, status, source):
    from datetime import date
    from apps.finance.models import FiscalPeriod, JournalEntry

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    period = FiscalPeriod.objects.create(name="Synthetic period", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
    JournalEntry.objects.create(number="SYNTHETIC-JOURNAL", entry_date=date(2026, 2, 1),
        period=period, narration="Synthetic", reference=payment.number, source=source, status=status)
    response = admin_client.delete(reverse("v1:billing:payment-detail", args=[payment.pk]))
    assert response.status_code == 409
    assert Payment.objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
def test_teacher_cannot_delete_an_unlinked_receipt(teacher_client, learner):
    payment = receive_payment(learner=learner, amount=Decimal("25"))
    assert teacher_client.delete(reverse("v1:billing:payment-detail", args=[payment.pk])).status_code == 403
    assert Payment.objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
def test_django_admin_enforces_receipt_delete_safeguard(invoice, learner):
    from django.contrib import admin
    from django.core.exceptions import PermissionDenied
    from django.test import RequestFactory
    from apps.accounts.models import User

    user = User.objects.create_superuser(username="synthetic_admin_delete", password="Test-Password-42")
    request = RequestFactory().post("/admin/billing/payment/")
    request.user = user
    model_admin = admin.site._registry[Payment]
    payment = receive_payment(learner=learner, amount=Decimal("25"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("25")}])
    assert not model_admin.has_delete_permission(request, payment)
    assert "delete_selected" not in model_admin.get_actions(request)
    with pytest.raises(PermissionDenied):
        model_admin.delete_model(request, payment)
    assert Payment.objects.filter(pk=payment.pk).exists()

    unlinked = receive_payment(learner=learner, amount=Decimal("5"))
    assert model_admin.has_delete_permission(request, unlinked)
    model_admin.delete_model(request, unlinked)
    assert not Payment.objects.filter(pk=unlinked.pk).exists()
    assert Payment.all_objects.get(pk=unlinked.pk).deleted_by_id == user.pk


@pytest.mark.django_db
def test_receipt_financial_fields_cannot_be_edited_but_note_can(admin_client, invoice, learners):
    payment = receive_payment(learner=learners[0], amount=Decimal("25"),
                              allocations=[{"invoice": invoice.pk, "amount": Decimal("20")}])
    url = reverse("v1:billing:payment-detail", args=[payment.pk])
    for payload in ({"amount": "100"}, {"learner": learners[1].pk}, {"method": "card"},
                    {"received_on": "2026-01-01"}, {"reference": "rewritten"},
                    {"note": "Attempt", "amount": "100"}):
        response = admin_client.patch(url, payload, format="json")
        assert response.status_code == 400
        assert response.data["error"]["code"] == "immutable_receipt"
    payment.refresh_from_db()
    assert payment.amount == Decimal("25") and payment.learner_id == learners[0].pk
    assert payment.unallocated == Decimal("5")
    response = admin_client.patch(url, {"note": "Synthetic correction note"}, format="json")
    assert response.status_code == 200
    payment.refresh_from_db()
    assert payment.note == "Synthetic correction note" and payment.amount == Decimal("25")
    invoice.refresh_from_db()
    assert invoice.amount_paid == Decimal("20")


@pytest.mark.django_db
def test_note_edit_does_not_restore_receipt_deleted_after_initial_read(admin_client, learner, monkeypatch):
    from django.utils import timezone
    from apps.billing.serializers import PaymentSerializer

    payment = receive_payment(learner=learner, amount=Decimal("25"))
    original_validate = PaymentSerializer.validate
    def delete_after_validation(serializer, attrs):
        result = original_validate(serializer, attrs)
        # Emulate a pre-existing out-of-band database write, bypassing the
        # application guard, to exercise the API's stale-object handling.
        from django.db.models import QuerySet
        QuerySet.update(Payment.objects.filter(pk=payment.pk), deleted_at=timezone.now())
        return result
    monkeypatch.setattr(PaymentSerializer, "validate", delete_after_validation)
    response = admin_client.patch(reverse("v1:billing:payment-detail", args=[payment.pk]),
                                  {"note": "Synthetic note"}, format="json")
    assert response.status_code == 404
    assert not Payment.objects.filter(pk=payment.pk).exists()


@pytest.mark.django_db
def test_django_admin_makes_existing_receipt_financial_fields_read_only(invoice, learner):
    from django.contrib import admin
    from django.test import RequestFactory
    from apps.accounts.models import User

    user = User.objects.create_superuser(username="synthetic_admin_edit", password="Test-Password-42")
    request = RequestFactory().get("/admin/billing/payment/")
    request.user = user
    payment = receive_payment(learner=learner, amount=Decimal("25"))
    model_admin = admin.site._registry[Payment]
    readonly = model_admin.get_readonly_fields(request, payment)
    assert {"learner", "amount", "method", "reference", "received_on", "deleted_at", "deleted_by"} <= set(readonly)
    assert "note" not in readonly
    form = model_admin.get_form(request, payment)()
    assert "note" in form.fields and "amount" not in form.fields and "learner" not in form.fields
    inline = model_admin.get_inline_instances(request, payment)[0]
    assert not inline.has_add_permission(request, payment)
    assert not inline.has_change_permission(request, payment)
    assert not inline.has_delete_permission(request, payment)


@pytest.mark.django_db
def test_django_admin_cannot_bypass_receipt_creation_service(client, learner):
    from django.contrib import admin
    from django.test import RequestFactory
    from apps.accounts.models import User

    user = User.objects.create_superuser(username="synthetic_admin_add", password="Test-Password-42")
    request = RequestFactory().get("/admin/billing/payment/add/")
    request.user = user
    assert not admin.site._registry[Payment].has_add_permission(request)
    client.force_login(user)
    assert client.get(reverse("admin:billing_payment_add")).status_code == 403
    assert client.post(reverse("admin:billing_payment_add"), {}).status_code == 403
    response = client.post(reverse("v1:billing:payment-list"),
                           {"learner": learner.pk, "amount": "25"}, content_type="application/json")
    assert response.status_code == 201


@pytest.mark.django_db(transaction=True)
def test_allocation_and_deletion_cannot_leave_an_allocation_on_a_deleted_receipt(enrolment, structure):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.core.management import call_command
    from django.db import close_old_connections, connections
    from apps.billing.services import invoicing_service, payment_service
    from apps.billing.services.invoicing_service import BillingError

    call_command("seed_foundation", verbosity=0)
    invoice = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)
    payment = receive_payment(learner=enrolment.learner, amount=Decimal("25"))
    barrier = Barrier(2, timeout=10)

    def perform(action):
        close_old_connections()
        try:
            barrier.wait()
            try:
                if action == "allocate":
                    payment_service.allocate(payment=payment, invoice_id=invoice.pk, amount=Decimal("25"))
                else:
                    payment_service.delete_unlinked_payment(payment=payment)
                return action
            except BillingError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = set(executor.map(perform, ("allocate", "delete")))
    assert outcomes in ({"allocate", "payment_has_dependencies"}, {"delete", "payment_not_found"})
    if "allocate" in outcomes:
        assert Payment.objects.filter(pk=payment.pk).exists()
        assert payment.allocations.count() == 1
    else:
        assert not Payment.objects.filter(pk=payment.pk).exists()
        assert payment.allocations.count() == 0
