import hashlib
from decimal import Decimal
from urllib.parse import urlencode
from unittest.mock import patch

import pytest

from apps.billing.models import OnlinePaymentAttempt, Payment
from apps.billing.services.paynow_reconciliation import accept_callback, confirm_status, post_confirmed
from apps.billing.services.paynow_verification import PaynowVerificationError

pytestmark = pytest.mark.django_db


def response(attempt, *, status="Paid", amount="25.0000", provider="paynow-123", key="test-key"):
    fields = [("reference", str(attempt.reference)), ("amount", amount), ("paynowreference", provider), ("status", status)]
    digest = hashlib.sha512(("".join(value for _, value in fields) + key).encode()).hexdigest().upper()
    return urlencode(fields + [("hash", digest)])


def test_confirmed_payment_is_posted_once_as_credit(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25.0000"))
    assert confirm_status(attempt_id=attempt.pk, response_body=response(attempt), integration_key="test-key").status == "confirmed"
    first = post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    second = post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    assert first.pk == second.pk and first.amount == Decimal("25") and first.unallocated == Decimal("25")
    assert Payment.objects.filter(pk=first.pk).count() == 1
    attempt.refresh_from_db()
    assert attempt.status == "posted" and attempt.payment_id == first.pk


def test_callback_matches_an_existing_started_attempt_and_is_idempotent(learner):
    from django.utils import timezone

    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"),
        initiation_state="sending", initiation_started_at=timezone.now())
    body = response(attempt)
    assert accept_callback(response_body=body, integration_key="test-key").status == "confirmed"
    assert accept_callback(response_body=body, integration_key="test-key").status == "confirmed"
    attempt.refresh_from_db()
    assert attempt.payment_id is None and not Payment.objects.filter(learner=learner).exists()


def test_callback_rejects_unstarted_attempt_and_ambiguous_or_tampered_status(learner):
    from django.utils import timezone

    unstarted = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    with pytest.raises(PaynowVerificationError):
        accept_callback(response_body=response(unstarted), integration_key="test-key")
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"),
        initiation_state="unknown", initiation_started_at=timezone.now())
    body = response(attempt)
    for bad in (body + "&reference=" + str(attempt.reference), body.replace("Paid", "Failed"),
                response(attempt, amount="26"), "reference=not-a-uuid&status=Paid"):
        with pytest.raises(PaynowVerificationError):
            accept_callback(response_body=bad, integration_key="test-key")
    attempt.refresh_from_db()
    assert attempt.status == "pending" and attempt.provider_reference is None


def test_unpaid_or_mismatched_attempt_never_posts(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    assert confirm_status(attempt_id=attempt.pk, response_body=response(attempt, status="Created"), integration_key="test-key").status == "pending"
    with pytest.raises(ValueError):
        post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    with pytest.raises(PaynowVerificationError):
        confirm_status(attempt_id=attempt.pk, response_body=response(attempt, amount="26"), integration_key="test-key")
    assert not Payment.objects.filter(learner=learner).exists()


def test_provider_reference_cannot_be_reused(learner):
    first = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    second = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    confirm_status(attempt_id=first.pk, response_body=response(first), integration_key="test-key")
    with pytest.raises(ValueError):
        confirm_status(attempt_id=second.pk, response_body=response(second), integration_key="test-key")


def test_posting_failure_preserves_confirmed_status_for_retry(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    confirm_status(attempt_id=attempt.pk, response_body=response(attempt), integration_key="test-key")
    with patch("apps.billing.services.payment_service.receive_payment", side_effect=RuntimeError("ledger unavailable")):
        with pytest.raises(RuntimeError):
            post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None
    assert post_confirmed(attempt_id=attempt.pk, merchant_currency="USD").amount == Decimal("25")


def test_confirmed_attempt_cannot_post_in_an_unknown_or_different_currency(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"))
    confirm_status(attempt_id=attempt.pk, response_body=response(attempt), integration_key="test-key")
    with pytest.raises(ValueError):
        post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    attempt.currency_code = "ZWG"
    attempt.save(update_fields=["currency_code"])
    with pytest.raises(ValueError):
        post_confirmed(attempt_id=attempt.pk, merchant_currency="ZWG")
    assert not Payment.objects.filter(learner=learner).exists()


def test_confirmed_fractional_cent_attempt_cannot_be_posted(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25.0001"), currency_code="USD")
    confirm_status(attempt_id=attempt.pk, response_body=response(attempt, amount="25.0001"), integration_key="test-key")
    with pytest.raises(PaynowVerificationError):
        post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    assert not Payment.objects.filter(learner=learner).exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_posting_creates_one_receipt():
    from concurrent.futures import ThreadPoolExecutor
    from django.core.management import call_command
    from django.db import close_old_connections, connections
    from apps.learners.models import Learner
    call_command("seed_foundation", verbosity=0)
    learner = Learner.objects.create(admission_no="CONCURRENT-1", first_name="Demo", last_name="Learner", gender="female")
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    confirm_status(attempt_id=attempt.pk, response_body=response(attempt), integration_key="test-key")
    def post():
        close_old_connections()
        try:
            return post_confirmed(attempt_id=attempt.pk, merchant_currency="USD").pk
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as executor:
        receipt_ids = list(executor.map(lambda _: post(), range(2)))
    assert receipt_ids[0] == receipt_ids[1]
    assert Payment.objects.filter(learner=learner).count() == 1


@pytest.mark.django_db(transaction=True)
def test_refund_racing_settlement_is_always_flagged_for_review():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.core.management import call_command
    from django.db import close_old_connections, connections
    from apps.billing.models import OnlinePaymentReviewEvent
    from apps.learners.models import Learner

    call_command("seed_foundation", verbosity=0)
    learner = Learner.objects.create(admission_no="PAYNOW-REFUND-RACE", first_name="Test", last_name="Learner", gender="female")
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD")
    confirm_status(attempt_id=attempt.pk, response_body=response(attempt), integration_key="test-key")
    barrier = Barrier(2)

    def settle():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            try:
                post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
                return "posted"
            except ValueError:
                return "review"
        finally:
            connections.close_all()

    def refund():
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            confirm_status(attempt_id=attempt.pk, response_body=response(attempt, status="Refunded"), integration_key="test-key")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        settlement = pool.submit(settle)
        notice = pool.submit(refund)
        assert settlement.result(timeout=20) in ("posted", "review")
        notice.result(timeout=20)
    attempt.refresh_from_db()
    assert attempt.requires_review
    assert OnlinePaymentReviewEvent.objects.filter(attempt=attempt, provider_status="refunded").count() == 1
    assert Payment.objects.filter(learner=learner).count() <= 1
    with pytest.raises(ValueError):
        post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")


def test_database_rejects_posted_attempt_without_receipt(learner):
    from django.db import IntegrityError, transaction
    with pytest.raises(IntegrityError), transaction.atomic():
        OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"), status="posted", provider_reference="ref")


def test_a_cancelled_attempt_is_closed_and_a_later_paid_status_is_held_for_review(learner):
    """BR-BIL-024. Money reported after a cancellation is never posted automatically."""
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    closed = confirm_status(attempt_id=attempt.pk, response_body=response(attempt, status="Cancelled", provider="pn-9"),
                            integration_key="test-key")
    assert closed.status == "failed" and not closed.requires_review
    late = confirm_status(attempt_id=attempt.pk, response_body=response(attempt, provider="pn-9"), integration_key="test-key")
    assert late.status == "failed" and late.requires_review
    assert late.review_events.get().provider_status == "paid"
    with pytest.raises(ValueError):
        post_confirmed(attempt_id=attempt.pk, merchant_currency="USD")
    assert not Payment.objects.filter(learner=learner).exists()


def test_a_cancelled_status_for_a_confirmed_attempt_still_goes_to_review(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("25"))
    confirm_status(attempt_id=attempt.pk, response_body=response(attempt), integration_key="test-key")
    later = confirm_status(attempt_id=attempt.pk, response_body=response(attempt, status="Cancelled"), integration_key="test-key")
    assert later.status == "confirmed" and later.requires_review
