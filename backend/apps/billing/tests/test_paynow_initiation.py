from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.billing.models import OnlinePaymentAttempt
from apps.billing.services.paynow_initiation import (
    InitiationStateError, create_attempt, initiate_attempt, mark_stale_send_unknown,
)
from apps.billing.services.paynow_transport import PaynowTransportError
from apps.billing.services.paynow_verification import PaynowVerificationError

POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"


def params(attempt):
    return dict(attempt_id=attempt.pk, merchant_currency="USD", integration_id="1234", integration_key="test-key",
                result_url="https://school.example/result", return_url="https://school.example/portal",
                auth_email="guardian@example.com", phone="0771111111")


@pytest.mark.django_db
def test_attempt_is_marked_sending_before_provider_call_and_cannot_be_repeated(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.30"))

    def provider(**kwargs):
        attempt.refresh_from_db()
        assert attempt.initiation_state == "sending"
        assert kwargs["reference"] == attempt.reference
        return {"poll_url": POLL, "instructions": "Approve on your phone"}

    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", side_effect=provider) as mock:
        result = initiate_attempt(**params(attempt))
        assert result.initiation_state == "awaiting" and result.poll_url == POLL
        assert result.instructions == "Approve on your phone"
        with pytest.raises(InitiationStateError):
            initiate_attempt(**params(attempt))
        assert mock.call_count == 1


@pytest.mark.django_db
def test_timeout_remains_uncertain_and_is_never_automatically_retried(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.30"))
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", side_effect=PaynowTransportError("timeout")) as mock:
        with pytest.raises(PaynowTransportError):
            initiate_attempt(**params(attempt))
        attempt.refresh_from_db()
        assert attempt.initiation_state == "unknown" and attempt.status == "pending"
        with pytest.raises(InitiationStateError):
            initiate_attempt(**params(attempt))
        assert mock.call_count == 1


@pytest.mark.django_db
def test_invalid_local_input_does_not_start_or_send(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.3456"))
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as mock:
        with pytest.raises(PaynowVerificationError):
            initiate_attempt(**params(attempt))
        attempt.refresh_from_db()
        assert attempt.initiation_state == "ready" and attempt.initiation_started_at is None
        mock.assert_not_called()


@pytest.mark.django_db
def test_attempt_requires_merchant_currency_to_match_school_base(learner):
    with pytest.raises(ValueError):
        create_attempt(learner=learner, amount=Decimal("12.30"), merchant_currency="ZWG")
    assert not OnlinePaymentAttempt.objects.filter(learner=learner).exists()
    attempt = create_attempt(learner=learner, amount=Decimal("12.30"), merchant_currency="USD")
    assert attempt.currency_code == "USD" and attempt.initiation_state == "ready"
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as mock:
        with pytest.raises(ValueError):
            initiate_attempt(**{**params(attempt), "merchant_currency": "ZWG"})
        mock.assert_not_called()


@pytest.mark.django_db
def test_inactive_learner_cannot_create_or_start_a_payment(learner):
    attempt = create_attempt(learner=learner, amount=Decimal("12.30"), merchant_currency="USD")
    learner.is_active = False
    learner.save(update_fields=["is_active"])
    with pytest.raises(ValueError):
        create_attempt(learner=learner, amount=Decimal("12.30"), merchant_currency="USD")
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as mock:
        with pytest.raises(ValueError):
            initiate_attempt(**params(attempt))
        mock.assert_not_called()


@pytest.mark.django_db
def test_inconsistent_school_currency_blocks_an_attempt(learner):
    from apps.schoolsettings.models import School

    School.objects.filter(pk=1).update(base_currency=None)
    with pytest.raises(ValueError):
        create_attempt(learner=learner, amount=Decimal("12.30"), merchant_currency="USD")
    assert not OnlinePaymentAttempt.objects.filter(learner=learner).exists()


@pytest.mark.django_db
def test_stale_send_can_be_flagged_for_trace_but_not_resent(learner):
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.30"),
        initiation_state="sending", initiation_started_at=timezone.now() - timedelta(minutes=3))
    assert mark_stale_send_unknown(attempt_id=attempt.pk).initiation_state == "unknown"
    with pytest.raises(InitiationStateError):
        initiate_attempt(**params(attempt))


@pytest.mark.django_db
def test_database_rejects_awaiting_without_a_poll_url(learner):
    with pytest.raises(IntegrityError), transaction.atomic():
        OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.30"),
            initiation_state="awaiting", initiation_started_at=timezone.now())


@pytest.mark.django_db(transaction=True)
def test_start_refuses_an_enclosing_transaction(transactional_db):
    from apps.learners.models import Learner

    learner = Learner.objects.create(admission_no="PAYNOW-ATOMIC", first_name="Test", last_name="Learner", gender="female")
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.30"))
    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash") as mock:
        with transaction.atomic(), pytest.raises(RuntimeError):
            initiate_attempt(**params(attempt))
        mock.assert_not_called()
    attempt.refresh_from_db()
    assert attempt.initiation_state == "ready"


@pytest.mark.django_db(transaction=True)
def test_concurrent_starts_send_only_once(transactional_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.db import close_old_connections, connections
    from apps.learners.models import Learner
    from django.core.management import call_command

    call_command("seed_foundation", verbosity=0)
    learner = Learner.objects.create(admission_no="PAYNOW-RACE", first_name="Test", last_name="Learner", gender="female")
    attempt = OnlinePaymentAttempt.objects.create(learner=learner, currency_code="USD", amount=Decimal("12.30"))
    entered, release = Event(), Event()

    def provider(**kwargs):
        entered.set()
        if not release.wait(timeout=10):
            raise TimeoutError("Test release was not signalled")
        return {"poll_url": POLL, "instructions": "Approve on your phone"}

    def first_start():
        close_old_connections()
        try:
            return initiate_attempt(**params(attempt)).initiation_state
        finally:
            connections.close_all()

    with patch("apps.billing.services.paynow_initiation.paynow_transport.initiate_ecocash", side_effect=provider) as mock:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(first_start)
            try:
                assert entered.wait(timeout=10)
                with pytest.raises(InitiationStateError):
                    initiate_attempt(**params(attempt))
            finally:
                release.set()
            assert future.result(timeout=10) == "awaiting"
        assert mock.call_count == 1


@pytest.mark.django_db(transaction=True)
def test_attempt_creation_and_base_currency_change_cannot_reinterpret_money(transactional_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from django.core.management import call_command
    from django.db import close_old_connections, connections
    from apps.currency.services.currency_service import CurrencyError, set_base_currency
    from apps.learners.models import Learner
    from apps.schoolsettings.models import Currency

    call_command("seed_foundation", verbosity=0)
    learner = Learner.objects.create(admission_no="PAYNOW-CURRENCY", first_name="Test", last_name="Learner", gender="female")
    created, release, changing = Event(), Event(), Event()

    def create():
        close_old_connections()
        try:
            with transaction.atomic():
                row = create_attempt(learner=learner, amount=Decimal("12.30"), merchant_currency="USD")
                created.set()
                if not release.wait(timeout=10):
                    raise TimeoutError("Test release was not signalled")
                return row.pk
        finally:
            connections.close_all()

    def change():
        close_old_connections()
        try:
            changing.set()
            try:
                set_base_currency(currency=Currency.objects.get(code="ZWG"))
            except CurrencyError:
                return "refused"
            return "changed"
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(create)
        try:
            assert created.wait(timeout=10)
            second = pool.submit(change)
            assert changing.wait(timeout=10)
        finally:
            release.set()
        attempt_id = first.result(timeout=15)
        assert second.result(timeout=15) == "refused"
    assert OnlinePaymentAttempt.objects.get(pk=attempt_id).currency_code == "USD"
    assert Currency.objects.get(is_base=True).code == "USD"
