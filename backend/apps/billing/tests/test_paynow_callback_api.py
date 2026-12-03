from decimal import Decimal
from urllib.parse import urlencode
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.billing.models import OnlinePaymentAttempt, OnlinePaymentReviewEvent, Payment
from apps.billing.services.paynow_checkout_protocol import sign_fields

pytestmark = pytest.mark.django_db
KEY = "callback-test-key"
CONTENT_TYPE = "application/x-www-form-urlencoded"
POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"


@pytest.fixture(autouse=True)
def no_unmocked_provider_requests(monkeypatch):
    from apps.billing.services import paynow_transport

    def forbidden(*args, **kwargs):
        raise AssertionError("A test must explicitly mock every provider request")
    monkeypatch.setattr(paynow_transport, "_post_form", forbidden)


def body(attempt, amount="25.00", status="Paid"):
    fields = [("reference", str(attempt.reference)), ("paynowreference", "TEST-CALLBACK"),
              ("amount", amount), ("status", status), ("pollurl", POLL)]
    return urlencode([*fields, ("hash", sign_fields(fields, KEY))])


def test_callback_is_disabled_by_default(settings):
    settings.PAYNOW_CALLBACK_ENABLED = False
    settings.PAYNOW_INTEGRATION_KEY = KEY
    response = APIClient().post(reverse("v1:billing:paynow-callback"), "status=Paid", content_type=CONTENT_TYPE)
    assert response.status_code == 503


def test_callback_requires_a_key_even_when_enabled(settings):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = ""
    response = APIClient().post(reverse("v1:billing:paynow-callback"), "status=Paid", content_type=CONTENT_TYPE)
    assert response.status_code == 503


def test_signed_callback_confirms_once_without_posting_a_receipt(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = False
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"),
        initiation_state="sending", initiation_started_at=timezone.now())
    client = APIClient(enforce_csrf_checks=True)
    for _ in range(2):
        response = client.post(reverse("v1:billing:paynow-callback"), body(attempt), content_type=CONTENT_TYPE)
        assert response.status_code == 200
        assert response.data == {"status": "accepted"}
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None
    assert not Payment.objects.filter(learner=learner).exists()


def test_opt_in_settlement_posts_one_unallocated_receipt_for_repeated_callback(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now())
    client = APIClient(enforce_csrf_checks=True)
    url = reverse("v1:billing:paynow-callback")
    with patch("apps.billing.services.paynow_transport._post_form", return_value=body(attempt)):
        assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 200
        assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 200
    attempt.refresh_from_db()
    assert attempt.status == "posted" and attempt.payment_id is not None
    assert Payment.objects.filter(learner=learner).count() == 1
    assert attempt.payment.unallocated == Decimal("25")


def test_opt_in_settlement_preserves_confirmation_on_currency_mismatch(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "ZWG"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now())
    with patch("apps.billing.services.paynow_transport._post_form", return_value=body(attempt)):
        response = APIClient().post(reverse("v1:billing:paynow-callback"), body(attempt), content_type=CONTENT_TYPE)
    assert response.status_code == 503
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None
    assert not Payment.objects.filter(learner=learner).exists()


def test_nonpaid_update_does_not_trigger_posting_of_an_earlier_confirmation(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = False
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now())
    client = APIClient()
    url = reverse("v1:billing:paynow-callback")
    assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 200
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    assert client.post(url, body(attempt, status="Created"), content_type=CONTENT_TYPE).status_code == 200
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None
    with patch("apps.billing.services.paynow_transport._post_form", return_value=body(attempt)):
        assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 200
    attempt.refresh_from_db()
    assert attempt.status == "posted" and attempt.payment_id is not None


def test_settlement_waits_for_a_matching_signed_poll(settings, learner):
    from apps.billing.services.paynow_transport import PaynowTransportError

    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now())
    url = reverse("v1:billing:paynow-callback")
    client = APIClient()
    for result in (body(attempt, amount="26.00"), PaynowTransportError("timeout")):
        with patch("apps.billing.services.paynow_transport._post_form", side_effect=result if isinstance(result, Exception) else None,
                   return_value=result if isinstance(result, str) else None):
            assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 503
    attempt.refresh_from_db()
    assert attempt.status == "confirmed" and attempt.payment_id is None
    assert not Payment.objects.filter(learner=learner).exists()


def test_refund_callback_is_recorded_and_blocks_further_automatic_settlement(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now())
    client = APIClient()
    url = reverse("v1:billing:paynow-callback")
    with patch("apps.billing.services.paynow_transport._post_form", return_value=body(attempt)):
        assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 200
    for _ in range(2):
        assert client.post(url, body(attempt, status="Refunded"), content_type=CONTENT_TYPE).status_code == 503
    assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 503
    attempt.refresh_from_db()
    assert attempt.status == "posted" and attempt.requires_review
    assert Payment.objects.filter(learner=learner).count() == 1
    assert OnlinePaymentReviewEvent.objects.filter(attempt=attempt, provider_status="refunded").count() == 1


def test_dispute_before_paid_prevents_automatic_receipt(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="unknown", initiation_started_at=timezone.now())
    client = APIClient()
    url = reverse("v1:billing:paynow-callback")
    assert client.post(url, body(attempt, status="Disputed"), content_type=CONTENT_TYPE).status_code == 503
    assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 503
    attempt.refresh_from_db()
    assert attempt.status == "pending" and attempt.requires_review
    assert not Payment.objects.filter(learner=learner).exists()


def test_cancelled_update_after_payment_is_flagged_for_review(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now())
    client = APIClient()
    url = reverse("v1:billing:paynow-callback")
    with patch("apps.billing.services.paynow_transport._post_form", return_value=body(attempt)):
        assert client.post(url, body(attempt), content_type=CONTENT_TYPE).status_code == 200
    assert client.post(url, body(attempt, status="Cancelled"), content_type=CONTENT_TYPE).status_code == 503
    attempt.refresh_from_db()
    assert attempt.requires_review and attempt.status == "posted"
    assert OnlinePaymentReviewEvent.objects.filter(attempt=attempt, provider_status="cancelled").exists()


def test_callback_rejects_tampering_unstarted_attempts_and_wrong_content_type(settings, learner):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"),
        initiation_state="unknown", initiation_started_at=timezone.now())
    unstarted = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"))
    client = APIClient()
    url = reverse("v1:billing:paynow-callback")
    for invalid in (body(attempt).replace("Paid", "Failed"), body(attempt, amount="26.00"),
                    body(unstarted), body(attempt) + "&reference=" + str(attempt.reference)):
        assert client.post(url, invalid, content_type=CONTENT_TYPE).status_code == 400
    assert client.post(url, "{}", content_type="application/json").status_code == 400
    assert client.post(url, "x" * 16385, content_type=CONTENT_TYPE).status_code == 413
    attempt.refresh_from_db()
    assert attempt.status == "pending" and attempt.payment_id is None
