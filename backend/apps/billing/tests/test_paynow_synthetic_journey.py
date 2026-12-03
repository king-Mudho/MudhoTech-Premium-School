"""Provider-mocked payment journey; no real provider calls or records."""
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.billing.models import Payment
from apps.billing.services.paynow_checkout_protocol import sign_fields
from apps.billing.services.paynow_initiation import create_attempt, initiate_attempt
from apps.learners.models import Guardian, LearnerGuardian

POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"
KEY = "synthetic-key"


@pytest.mark.django_db
def test_mocked_payment_to_cashier_receipt_and_guardian_statement(settings, invoice, learner, cashier_client, teacher_client, admin_client):
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_INTEGRATION_KEY = KEY
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    guardian_user = User.objects.create_user(username="synthetic_payment_guardian", password="Synthetic-Password-24", user_type="guardian")
    guardian = Guardian.objects.create(user=guardian_user, first_name="Synthetic", last_name="Parent")
    LearnerGuardian.objects.create(guardian=guardian, learner=learner)
    parent = APIClient()
    parent.force_authenticate(user=guardian_user)

    attempt = create_attempt(learner=learner, amount=Decimal("25"), merchant_currency="USD")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash",
               return_value={"poll_url": POLL, "instructions": "Approve on your phone"}) as initiation:
        started = initiate_attempt(attempt_id=attempt.pk, merchant_currency="USD", integration_id="1234", integration_key=KEY,
            result_url="https://school.example/result", return_url="https://school.example/portal",
            auth_email="guardian@example.invalid", phone="0771111111")
    assert initiation.call_count == 1 and started.initiation_state == "awaiting"

    fields = [("reference", str(attempt.reference)), ("paynowreference", "SYNTHETIC-JOURNEY"),
              ("amount", "25.00"), ("status", "Paid"), ("pollurl", POLL)]
    signed = urlencode([*fields, ("hash", sign_fields(fields, KEY))])
    callback = reverse("v1:billing:paynow-callback")
    with patch("apps.billing.services.paynow_transport._post_form", return_value=signed):
        for _ in range(2):
            assert APIClient().post(callback, signed, content_type="application/x-www-form-urlencoded").status_code == 200
    attempt.refresh_from_db()
    assert attempt.status == "posted" and attempt.payment_id is not None
    assert Payment.objects.filter(learner=learner).count() == 1

    allocate = reverse("v1:billing:payment-allocate", args=[attempt.payment_id])
    assert teacher_client.post(allocate, {"invoice": invoice.pk, "amount": "20"}, format="json").status_code == 403
    assert cashier_client.post(allocate, {"invoice": invoice.pk, "amount": "20"}, format="json").status_code == 403
    assert admin_client.post(allocate, {"invoice": invoice.pk, "amount": "20"}, format="json").status_code == 200
    receipt = cashier_client.get(reverse("v1:billing:payment-receipt", args=[attempt.payment_id]))
    assert receipt.status_code == 200
    assert Decimal(receipt.data["allocated"]) == Decimal("20")
    assert Decimal(receipt.data["unallocated"]) == Decimal("5")
    statement = parent.get(reverse("v1:core:personal-statement", kwargs={"pk": learner.pk}))
    assert statement.status_code == 200
    assert Decimal(statement.data["total_paid"]) == Decimal("20")
    assert Decimal(statement.data["unallocated_credit"]) == Decimal("5")
