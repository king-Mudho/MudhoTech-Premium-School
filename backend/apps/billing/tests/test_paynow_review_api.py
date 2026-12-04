from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.billing.models import OnlinePaymentAttempt
from apps.billing.services.paynow_checkout_protocol import sign_fields
from apps.billing.services.paynow_reconciliation import confirm_status

pytestmark = pytest.mark.django_db


def test_finance_can_see_review_events_but_teacher_and_anonymous_cannot(
    cashier_client, teacher_client, learner,
):
    attempt = OnlinePaymentAttempt.objects.create(
        learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="unknown", initiation_started_at=timezone.now(),
    )
    fields = [("reference", str(attempt.reference)), ("paynowreference", "TEST-REF"),
              ("amount", "25.00"), ("status", "Refunded")]
    confirm_status(attempt_id=attempt.pk,
        response_body=urlencode([*fields, ("hash", sign_fields(fields, "key"))]), integration_key="key")
    url = reverse("v1:billing:paynow-review")
    response = cashier_client.get(url)
    assert response.status_code == 200
    row = response.data["results"][0]
    assert row["reference"] == str(attempt.reference)
    assert row["last_review_status"] == "refunded"
    assert row["last_provider_reference"] == "TEST-REF"
    assert row["amount"] == "25.0000" and row["currency"] == "USD"
    assert response.json()["results"][0]["last_review_at"]
    assert "poll_url" not in row and "payload_digest" not in row
    for search in (learner.admission_no, "TEST-REF", str(attempt.reference)):
        assert cashier_client.get(url, {"search": search}).data["count"] == 1
    assert cashier_client.get(url, {"search": "not-a-match"}).data["count"] == 0
    assert teacher_client.get(url).status_code == 403
    assert APIClient().get(url).status_code in (401, 403)


def test_confirmed_payment_without_receipt_appears_in_review_queue(cashier_client, learner):
    attempt = OnlinePaymentAttempt.objects.create(
        learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="sending", initiation_started_at=timezone.now(),
    )
    fields = [("reference", str(attempt.reference)), ("paynowreference", "PENDING-RECEIPT"),
              ("amount", "25.00"), ("status", "Paid")]
    confirm_status(attempt_id=attempt.pk,
        response_body=urlencode([*fields, ("hash", sign_fields(fields, "key"))]), integration_key="key")
    response = cashier_client.get(reverse("v1:billing:paynow-review"))
    row = response.data["results"][0]
    assert row["reference"] == str(attempt.reference)
    assert row["status"] == "confirmed" and row["receipt"] is None
    assert row["requires_review"] is False
    assert row["last_provider_reference"] == "PENDING-RECEIPT"
    assert cashier_client.get(reverse("v1:billing:paynow-review"), {"search": "PENDING-RECEIPT"}).data["count"] == 1


def test_finance_queue_includes_uncertain_attempts_without_retry_or_settlement(cashier_client, teacher_client, learner):
    now = timezone.now()
    common = {"learner": learner, "amount": Decimal("25"), "currency_code": "USD"}
    unknown = OnlinePaymentAttempt.objects.create(**common, initiation_state="unknown", initiation_started_at=now)
    stale = OnlinePaymentAttempt.objects.create(**common, initiation_state="sending", initiation_started_at=now - timedelta(minutes=3))
    fresh = OnlinePaymentAttempt.objects.create(**common, initiation_state="sending", initiation_started_at=now)
    ready = OnlinePaymentAttempt.objects.create(**common)
    stale_ready = OnlinePaymentAttempt.objects.create(**common, client_request_id=uuid4())
    OnlinePaymentAttempt.objects.filter(pk=stale_ready.pk).update(created_at=now - timedelta(minutes=3))
    url = reverse("v1:billing:paynow-review")
    response = cashier_client.get(url)
    assert response.status_code == 200
    rows = {row["reference"]: row for row in response.data["results"]}
    assert set(rows) == {str(unknown.reference), str(stale.reference), str(stale_ready.reference)}
    for attempt in (unknown, stale):
        row = rows[str(attempt.reference)]
        assert row["review_reason"] == "provider_outcome_unknown"
        assert row["initiation_state"] == attempt.initiation_state
        assert row["initiation_started_at"] is not None
        assert row["status"] == "pending" and row["receipt"] is None
        assert "poll_url" not in row
        attempt.refresh_from_db()
        assert attempt.status == "pending" and attempt.payment_id is None
    assert str(fresh.reference) not in rows and str(ready.reference) not in rows
    assert rows[str(stale_ready.reference)]["review_reason"] == "not_started"
    assert cashier_client.get(url, {"search": str(stale.reference)}).data["count"] == 1
    assert teacher_client.get(url).status_code == 403
    assert APIClient().get(url).status_code in (401, 403)


def test_an_attempt_left_awaiting_with_no_outcome_is_listed_for_review(cashier_client, learner):
    """BR-BIL-024. A lost callback must not leave the learner blocked where staff cannot see it."""
    poll = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"
    old = OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="awaiting", initiation_started_at=timezone.now() - timedelta(minutes=31), poll_url=poll)
    OnlinePaymentAttempt.objects.create(learner=learner, amount=Decimal("25"), currency_code="USD",
        initiation_state="awaiting", initiation_started_at=timezone.now() - timedelta(minutes=5), poll_url=poll)
    rows = cashier_client.get(reverse("v1:billing:paynow-review")).data["results"]
    assert [row["reference"] for row in rows] == [str(old.reference)]
    assert rows[0]["review_reason"] == "provider_outcome_unknown"
