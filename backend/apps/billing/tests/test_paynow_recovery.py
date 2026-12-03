from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from django.utils import timezone

from apps.billing.models import OnlinePaymentAttempt, Payment
from apps.billing.services.paynow_checkout_protocol import sign_fields
from apps.billing.services.paynow_initiation import InitiationStateError
from apps.billing.services.paynow_recovery import poll_attempt, trace_attempt
from apps.billing.services.paynow_verification import PaynowVerificationError

pytestmark = pytest.mark.django_db
KEY = "test-key"
POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"


def signed_status(attempt, *, amount="12.30", status="Paid"):
    fields = [("reference", str(attempt.reference)), ("paynowreference", "SYNTHETIC"),
              ("amount", amount), ("status", status), ("pollurl", POLL)]
    return urlencode([*fields, ("hash", sign_fields(fields, KEY))])


def test_trace_recovers_poll_url_and_confirms_paid_without_posting(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"),
        initiation_state="unknown", initiation_started_at=timezone.now())
    verified = {"found": True, "status": {"paid": True, "status": "Paid", "poll_url": POLL}}
    with patch("apps.billing.services.paynow_recovery.paynow_transport._trace_with_body", return_value=(verified, signed_status(attempt))):
        result = trace_attempt(attempt_id=attempt.pk, integration_id="1234", integration_key=KEY)
    attempt.refresh_from_db()
    assert result["confirmed"] and attempt.status == "confirmed"
    assert attempt.initiation_state == "awaiting" and attempt.poll_url == POLL
    assert attempt.payment_id is None and not Payment.objects.filter(learner=learner).exists()


def test_unmatched_or_unsigned_trace_cannot_confirm_even_if_helper_is_wrong(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"),
        initiation_state="unknown", initiation_started_at=timezone.now())
    verified = {"found": True, "status": {"paid": True, "status": "Paid", "poll_url": POLL}}
    with patch("apps.billing.services.paynow_recovery.paynow_transport._trace_with_body", return_value=(verified, signed_status(attempt, amount="13.30"))):
        with pytest.raises(PaynowVerificationError):
            trace_attempt(attempt_id=attempt.pk, integration_id="1234", integration_key=KEY)
    attempt.refresh_from_db()
    assert attempt.status == "pending" and attempt.initiation_state == "unknown"


def test_trace_not_found_leaves_the_attempt_unresolved(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"),
        initiation_state="unknown", initiation_started_at=timezone.now())
    with patch("apps.billing.services.paynow_recovery.paynow_transport._trace_with_body", return_value=({"found": False}, "")):
        assert trace_attempt(attempt_id=attempt.pk, integration_id="1234", integration_key=KEY) == {"found": False, "confirmed": False}
    attempt.refresh_from_db()
    assert attempt.status == "pending" and attempt.initiation_state == "unknown"


def test_poll_confirmation_is_idempotent_and_does_not_issue_receipt(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"),
        initiation_state="awaiting", initiation_started_at=timezone.now(), poll_url=POLL)
    verified = {"paid": True, "status": "Paid"}
    with patch("apps.billing.services.paynow_recovery.paynow_transport._poll_with_body", return_value=(verified, signed_status(attempt))):
        assert poll_attempt(attempt_id=attempt.pk, integration_key=KEY)["confirmed"]
        assert poll_attempt(attempt_id=attempt.pk, integration_key=KEY)["confirmed"]
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None
    assert not Payment.objects.filter(learner=learner).exists()


def test_trace_uses_transport_signature_checks_through_to_confirmation(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"),
        initiation_state="unknown", initiation_started_at=timezone.now())
    with patch("apps.billing.services.paynow_transport._post_form", return_value=signed_status(attempt)):
        result = trace_attempt(attempt_id=attempt.pk, integration_id="1234", integration_key=KEY)
        assert result["found"] and result["confirmed"]
        assert poll_attempt(attempt_id=attempt.pk, integration_key=KEY)["confirmed"]
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None


def test_polled_refund_is_recorded_for_review_and_not_confirmed(learner):
    from apps.billing.models import OnlinePaymentReviewEvent

    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"),
        initiation_state="awaiting", initiation_started_at=timezone.now(), poll_url=POLL)
    with patch("apps.billing.services.paynow_transport._post_form", return_value=signed_status(attempt, status="Refunded")):
        result = poll_attempt(attempt_id=attempt.pk, integration_key=KEY)
    attempt.refresh_from_db()
    assert result["requires_review"] and not result["confirmed"] and attempt.requires_review
    assert OnlinePaymentReviewEvent.objects.filter(attempt=attempt, provider_status="refunded").count() == 1


def test_unstarted_attempt_cannot_be_polled_or_traced(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("12.30"))
    with pytest.raises(InitiationStateError):
        trace_attempt(attempt_id=attempt.pk, integration_id="1234", integration_key=KEY)
    with pytest.raises(InitiationStateError):
        poll_attempt(attempt_id=attempt.pk, integration_key=KEY)
