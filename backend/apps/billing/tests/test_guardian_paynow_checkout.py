"""Mocked, isolated guardian checkout tests; never contact a provider."""
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.billing.models import OnlinePaymentAttempt, Payment
from apps.billing.services.paynow_checkout_protocol import sign_fields
from apps.billing.services.paynow_transport import PaynowTransportError
from apps.learners.models import Guardian, LearnerGuardian

pytestmark = pytest.mark.django_db
POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"


@pytest.fixture
def guardian_client(learner):
    user = User.objects.create_user(username="synthetic_checkout_guardian", password="Synthetic-Password-24", user_type="guardian")
    guardian = Guardian.objects.create(user=user, first_name="Synthetic", last_name="Parent")
    LearnerGuardian.objects.create(guardian=guardian, learner=learner)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def configured_checkout(settings, monkeypatch):
    from apps.billing.services import paynow_initiation, paynow_transport

    def forbid_provider(**kwargs):
        raise AssertionError("A test must explicitly mock every provider request")
    def forbid_transport(*args, **kwargs):
        raise AssertionError("A test must explicitly mock every provider request")
    monkeypatch.setattr(paynow_initiation.paynow_transport, "initiate_ecocash", forbid_provider)
    monkeypatch.setattr(paynow_transport, "_post_form", forbid_transport)
    settings.PAYNOW_CHECKOUT_ENABLED = True
    settings.PAYNOW_CALLBACK_ENABLED = True
    settings.PAYNOW_SETTLEMENT_ENABLED = True
    settings.PAYNOW_INTEGRATION_ID = "1234"
    settings.PAYNOW_INTEGRATION_KEY = "synthetic-secret"
    settings.PAYNOW_MERCHANT_CURRENCY = "USD"
    settings.PAYNOW_RESULT_URL = "https://school.example/result"
    settings.PAYNOW_RETURN_URL = "https://school.example/portal"


def payload(learner, **changes):
    return {"learner": learner.pk, "amount": "25.00", "phone": "0771111111",
            "email": "guardian@example.invalid", "request_id": str(uuid4()), **changes}


def test_checkout_is_disabled_without_all_required_switches(guardian_client, invoice, learner, settings):
    settings.PAYNOW_CHECKOUT_ENABLED = False
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        response = guardian_client.post(reverse("v1:billing:paynow-checkout"), payload(learner), format="json")
    assert response.status_code == 503 and not OnlinePaymentAttempt.objects.exists()
    provider.assert_not_called()


@pytest.mark.parametrize("missing", ["PAYNOW_CALLBACK_ENABLED", "PAYNOW_SETTLEMENT_ENABLED", "PAYNOW_INTEGRATION_ID", "PAYNOW_INTEGRATION_KEY", "PAYNOW_RESULT_URL", "PAYNOW_RETURN_URL"])
def test_checkout_requires_each_guard_and_configuration(guardian_client, invoice, learner, configured_checkout, settings, missing):
    setattr(settings, missing, False if missing.endswith("ENABLED") else "")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        result = guardian_client.post(reverse("v1:billing:paynow-checkout"), payload(learner), format="json")
    assert result.status_code == 503 and not OnlinePaymentAttempt.objects.exists()
    provider.assert_not_called()


@pytest.mark.parametrize(("setting", "value"), [
    ("PAYNOW_INTEGRATION_ID", "not-a-number"),
    ("PAYNOW_RESULT_URL", "http://school.example/callback"),
    ("PAYNOW_RETURN_URL", "https://user:secret@school.example/return"),
    ("PAYNOW_MERCHANT_CURRENCY", "ZWG"),
])
def test_checkout_rejects_invalid_configuration_before_sending(guardian_client, invoice, learner, configured_checkout, settings, setting, value):
    setattr(settings, setting, value)
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        response = guardian_client.post(reverse("v1:billing:paynow-checkout"), payload(learner), format="json")
    assert response.status_code == 503 and not OnlinePaymentAttempt.objects.exists()
    assert "secret" not in str(response.data)
    provider.assert_not_called()


def test_checkout_is_scoped_and_replay_safe(guardian_client, invoice, learner, configured_checkout):
    request = payload(learner)
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash",
               return_value={"poll_url": POLL, "instructions": "Approve on your phone"}) as provider:
        first = guardian_client.post(url, request, format="json")
        repeated = guardian_client.post(url, request, format="json")
        different = guardian_client.post(url, {**request, "amount": "26.00"}, format="json")
        another = guardian_client.post(url, payload(learner), format="json")
    assert first.status_code == repeated.status_code == 202
    assert first.data["reference"] == repeated.data["reference"]
    assert first.data["initiation_state"] == "awaiting"
    assert different.status_code == another.status_code == 409
    assert provider.call_count == 1 and OnlinePaymentAttempt.objects.count() == 1
    assert not Payment.objects.filter(learner=learner).exists()
    assert "poll_url" not in first.data and "synthetic-secret" not in str(first.data)
    assert "0771111111" not in str(first.data) and "guardian@example.invalid" not in str(first.data)
    status_url = reverse("v1:billing:paynow-checkout-status", args=[first.data["reference"]])
    assert guardian_client.get(status_url).status_code == 200
    listed = guardian_client.get(url, {"learner": learner.pk})
    assert listed.status_code == 200 and len(listed.data["results"]) == 1
    assert "poll_url" not in str(listed.data) and "synthetic-secret" not in str(listed.data)
    assert "0771111111" not in str(listed.data) and "guardian@example.invalid" not in str(listed.data)
    assert APIClient().get(status_url).status_code in (401, 403)


def test_checkout_timeout_keeps_original_attempt_and_does_not_resend(guardian_client, invoice, learner, configured_checkout):
    request = payload(learner)
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", side_effect=PaynowTransportError("synthetic-secret")) as provider:
        first = guardian_client.post(url, request, format="json")
        again = guardian_client.post(url, request, format="json")
    assert first.status_code == again.status_code == 202
    assert first.data["initiation_state"] == again.data["initiation_state"] == "unknown"
    assert first.data["reference"] == again.data["reference"] and provider.call_count == 1
    assert "synthetic-secret" not in str(first.data) and "0771111111" not in str(first.data)
    assert not Payment.objects.filter(learner=learner).exists()


def test_checkout_denies_other_guardians_and_excess_amount(guardian_client, invoice, learner, learners, configured_checkout):
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        assert guardian_client.post(url, payload(learners[1]), format="json").status_code == 404
        assert guardian_client.post(url, payload(learner, amount="351.00"), format="json").status_code == 409
        provider.assert_not_called()
    assert not OnlinePaymentAttempt.objects.exists()


@pytest.mark.parametrize("changes", [
    {"amount": 25.0}, {"amount": "0"}, {"amount": "0.001"},
    {"phone": "not-a-phone"}, {"email": "invalid"}, {"request_id": "not-a-uuid"},
])
def test_checkout_rejects_invalid_input_without_reserving_or_sending(guardian_client, invoice, learner, configured_checkout, changes):
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        response = guardian_client.post(reverse("v1:billing:paynow-checkout"), payload(learner, **changes), format="json")
    assert response.status_code == 400
    assert not OnlinePaymentAttempt.objects.exists()
    provider.assert_not_called()


def test_checkout_accounts_for_existing_unallocated_credit(guardian_client, invoice, learner, configured_checkout):
    from apps.billing.services.payment_service import receive_payment

    receive_payment(learner=learner, amount=Decimal("100"))
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        response = guardian_client.post(reverse("v1:billing:paynow-checkout"), payload(learner, amount="251.00"), format="json")
    assert response.status_code == 409 and response.data["error"]["code"] == "amount_exceeds_balance"
    provider.assert_not_called()
    assert not OnlinePaymentAttempt.objects.exists()


def test_session_checkout_requires_csrf(learner, invoice, configured_checkout):
    user = User.objects.create_user(username="synthetic_checkout_session", password="Synthetic-Password-24", user_type="guardian")
    guardian = Guardian.objects.create(user=user, first_name="Synthetic", last_name="Session")
    LearnerGuardian.objects.create(guardian=guardian, learner=learner)
    client = APIClient(enforce_csrf_checks=True)
    assert client.get(reverse("v1:accounts:csrf")).status_code == 200
    login = client.post(reverse("v1:accounts:login"), {"username": user.username, "password": "Synthetic-Password-24"},
                        format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert login.status_code == 200
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", return_value={"poll_url": POLL, "instructions": "Approve"}) as provider:
        assert client.post(url, payload(learner), format="json").status_code == 403
        assert not OnlinePaymentAttempt.objects.exists()
        response = client.post(url, payload(learner), format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert response.status_code == 202 and provider.call_count == 1


def test_checkout_status_is_not_visible_to_another_guardian(guardian_client, invoice, learner, configured_checkout):
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", return_value={"poll_url": POLL, "instructions": "Approve"}):
        result = guardian_client.post(url, payload(learner), format="json")
    other_user = User.objects.create_user(username="synthetic_other_guardian", password="Synthetic-Password-24", user_type="guardian")
    other_guardian = Guardian.objects.create(user=other_user, first_name="Synthetic", last_name="Other")
    LearnerGuardian.objects.create(guardian=other_guardian, learner=learner)
    other = APIClient()
    other.force_authenticate(user=other_user)
    assert other.get(reverse("v1:billing:paynow-checkout-status", args=[result.data["reference"]])).status_code == 404
    assert other.get(url, {"learner": learner.pk}).data["results"] == []


def test_checkout_request_id_cannot_be_reused_for_another_linked_learner(guardian_client, invoice, learner, learners, configured_checkout):
    guardian = learner.guardian_links.get().guardian
    LearnerGuardian.objects.create(guardian=guardian, learner=learners[1])
    request = payload(learner)
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", return_value={"poll_url": POLL, "instructions": "Approve"}) as provider:
        assert guardian_client.post(url, request, format="json").status_code == 202
        response = guardian_client.post(url, {**request, "learner": learners[1].pk}, format="json")
    assert response.status_code == 409 and response.data["error"]["code"] == "request_conflict"
    assert provider.call_count == 1 and OnlinePaymentAttempt.objects.count() == 1


def test_mocked_checkout_callback_posts_once_and_guardian_sees_status(guardian_client, invoice, learner, configured_checkout):
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", return_value={"poll_url": POLL, "instructions": "Approve"}):
        started = guardian_client.post(url, payload(learner), format="json")
    assert started.status_code == 202
    attempt = OnlinePaymentAttempt.objects.get(reference=started.data["reference"])
    fields = [("reference", str(attempt.reference)), ("paynowreference", "SYNTHETIC-CHECKOUT"),
              ("amount", "25.00"), ("status", "Paid"), ("pollurl", POLL)]
    body = urlencode([*fields, ("hash", sign_fields(fields, "synthetic-secret"))])
    callback = reverse("v1:billing:paynow-callback")
    with patch("apps.billing.services.paynow_transport._post_form", return_value=body):
        for _ in range(2):
            assert APIClient().post(callback, body, content_type="application/x-www-form-urlencoded").status_code == 200
    attempt.refresh_from_db()
    assert attempt.status == "posted" and Payment.objects.filter(learner=learner).count() == 1
    status_response = guardian_client.get(reverse("v1:billing:paynow-checkout-status", args=[attempt.reference]))
    assert status_response.status_code == 200 and status_response.data["status"] == "posted"
    statement = guardian_client.get(reverse("v1:core:personal-statement", kwargs={"pk": learner.pk}))
    assert statement.status_code == 200 and Decimal(statement.data["unallocated_credit"]) == Decimal("25")


def test_checkout_rejects_unlinked_inactive_or_non_guardian_users(guardian_client, invoice, learner, configured_checkout):
    url = reverse("v1:billing:paynow-checkout")
    guardian = learner.guardian_links.get().guardian
    guardian.is_active = False
    guardian.save(update_fields=["is_active"])
    assert guardian_client.post(url, payload(learner), format="json").status_code == 404
    student = User.objects.create_user(username="synthetic_checkout_student", password="Synthetic-Password-24", user_type="learner")
    client = APIClient()
    client.force_authenticate(user=student)
    assert client.post(url, payload(learner), format="json").status_code == 404
    assert APIClient().post(url, payload(learner), format="json").status_code in (401, 403)
    assert not OnlinePaymentAttempt.objects.exists()


def test_checkout_handles_learner_deactivation_after_initial_check(guardian_client, invoice, learner, configured_checkout, monkeypatch):
    from apps.billing import paynow_checkout
    from apps.learners.models import Learner

    original = paynow_checkout._guardian_learner
    def deactivate_after_check(user, learner_id):
        result = original(user, learner_id)
        Learner.objects.filter(pk=result.pk).update(is_active=False)
        return result
    monkeypatch.setattr(paynow_checkout, "_guardian_learner", deactivate_after_check)
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as provider:
        response = guardian_client.post(reverse("v1:billing:paynow-checkout"), payload(learner), format="json")
    assert response.status_code == 404 and not OnlinePaymentAttempt.objects.exists()
    provider.assert_not_called()


@pytest.fixture
def fresh_checkout_catalog(transactional_db):
    from django.core.management import call_command
    call_command("seed_foundation", verbosity=0)


@pytest.mark.django_db(transaction=True)
def test_concurrent_checkout_requests_send_only_once(fresh_checkout_catalog, enrolment, structure, configured_checkout):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import close_old_connections, connections
    from apps.billing.services.invoicing_service import raise_invoice

    learner = enrolment.learner
    raise_invoice(enrolment=enrolment, structure=structure)
    user = User.objects.create_user(username="synthetic_checkout_race", password="Synthetic-Password-24", user_type="guardian")
    guardian = Guardian.objects.create(user=user, first_name="Synthetic", last_name="Race")
    LearnerGuardian.objects.create(guardian=guardian, learner=learner)
    other_user = User.objects.create_user(username="synthetic_checkout_race_other", password="Synthetic-Password-24", user_type="guardian")
    other_guardian = Guardian.objects.create(user=other_user, first_name="Synthetic", last_name="Other")
    LearnerGuardian.objects.create(guardian=other_guardian, learner=learner)
    request = payload(learner)
    url = reverse("v1:billing:paynow-checkout")
    entered, release = Event(), Event()

    def provider(**kwargs):
        entered.set()
        if not release.wait(timeout=15):
            raise TimeoutError("Synthetic test timed out")
        return {"poll_url": POLL, "instructions": "Approve"}

    def start_first():
        close_old_connections()
        try:
            worker = APIClient()
            worker.force_authenticate(user=user)
            return worker.post(url, request, format="json")
        finally:
            connections.close_all()

    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", side_effect=provider) as mocked:
        with ThreadPoolExecutor(max_workers=1) as executor:
            first = executor.submit(start_first)
            try:
                assert entered.wait(timeout=15)
                client = APIClient()
                client.force_authenticate(user=user)
                repeated = client.post(url, request, format="json")
                other_client = APIClient()
                other_client.force_authenticate(user=other_user)
                other = other_client.post(url, payload(learner), format="json")
                assert repeated.status_code == 202 and repeated.data["initiation_state"] == "sending"
                assert other.status_code == 409
            finally:
                release.set()
            completed = first.result(timeout=15)
    assert completed.status_code == 202 and completed.data["reference"] == repeated.data["reference"]
    assert mocked.call_count == 1 and OnlinePaymentAttempt.objects.filter(learner=learner).count() == 1


@pytest.mark.parametrize("provider_status", ["Cancelled", "Failed"])
def test_a_declined_prompt_closes_the_attempt_and_a_new_payment_can_start(
    guardian_client, invoice, learner, configured_checkout, provider_status
):
    """BR-BIL-024. A signed cancelled or failed status ends the attempt without money."""
    url = reverse("v1:billing:paynow-checkout")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash",
               return_value={"poll_url": POLL, "instructions": "Approve"}):
        started = guardian_client.post(url, payload(learner), format="json")
        attempt = OnlinePaymentAttempt.objects.get(reference=started.data["reference"])
        fields = [("reference", str(attempt.reference)), ("paynowreference", "SYNTHETIC-DECLINED"),
                  ("amount", "25.00"), ("status", provider_status), ("pollurl", POLL)]
        body = urlencode([*fields, ("hash", sign_fields(fields, "synthetic-secret"))])
        callback = APIClient().post(reverse("v1:billing:paynow-callback"), body,
                                    content_type="application/x-www-form-urlencoded")
        assert callback.status_code == 200
        attempt.refresh_from_db()
        assert attempt.status == "failed" and not attempt.requires_review and attempt.payment_id is None
        again = guardian_client.post(url, payload(learner), format="json")
    assert again.status_code == 202, again.data
    assert not Payment.objects.filter(learner=learner).exists()
    listed = guardian_client.get(url, {"learner": learner.pk}).data["results"]
    assert sorted(item["status"] for item in listed) == ["failed", "pending"]
