"""Durable, single-send Paynow initiation. Not exposed through an API yet.

Callers must authenticate the payer, validate their link to the learner and
agree the merchant currency before creating an attempt or calling this module.
Never pass credentials or the returned poll URL to a browser.
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.billing.models import OnlinePaymentAttempt
from apps.learners.models import Learner
from apps.billing.services import paynow_transport
from apps.billing.services.paynow_checkout_protocol import build_ecocash_request, validate_exact_amount
from apps.billing.services.paynow_currency import lock_matching_base_currency

STALE_SEND_AFTER = timedelta(minutes=2)


class InitiationStateError(ValueError):
    pass


def create_attempt(*, learner, amount, merchant_currency, actor=None):
    """Create an attempt only when the configured merchant and base currencies match.

    Authentication and the guardian-to-learner relationship are the caller's
    responsibility. This helper is not exposed to any portal.
    """
    value = validate_exact_amount(amount)
    with transaction.atomic():
        lock_matching_base_currency(merchant_currency)
        learner = Learner.objects.select_for_update().get(pk=learner.pk)
        if not learner.is_active:
            raise ValueError("Cannot create a payment attempt for an inactive learner")
        return OnlinePaymentAttempt.objects.create(
            learner=learner, amount=value, currency_code=merchant_currency,
            created_by=actor, updated_by=actor,
        )


def initiate_attempt(*, attempt_id, merchant_currency, integration_id, integration_key, result_url,
                     return_url, auth_email, phone):
    """Persist a send before calling Paynow exactly once for this attempt.

    Any exception after the send begins leaves an uncertain state. A caller must
    trace that original attempt instead of sending a replacement transaction.
    """
    # Must commit the sending marker before the external side effect. Refuse
    # calls inside a larger transaction instead of risking a rollback afterward.
    with transaction.atomic(durable=True):
        lock_matching_base_currency(merchant_currency)
        attempt = OnlinePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        if attempt.status != "pending" or attempt.initiation_state != "ready":
            raise InitiationStateError("This payment attempt has already been started or completed.")
        if attempt.currency_code != merchant_currency:
            raise ValueError("The payment attempt currency does not match the merchant currency")
        if not Learner.objects.select_for_update().get(pk=attempt.learner_id).is_active:
            raise ValueError("Cannot start a payment for an inactive learner")
        args = dict(integration_id=integration_id, integration_key=integration_key,
                    reference=attempt.reference, amount=attempt.amount,
                    result_url=result_url, return_url=return_url,
                    auth_email=auth_email, phone=phone)
        # Reject local configuration and input errors before the send is recorded.
        build_ecocash_request(**args)
        attempt.initiation_state = "sending"
        attempt.initiation_started_at = timezone.now()
        attempt.save(update_fields=["initiation_state", "initiation_started_at", "updated_at"])

    try:
        result = paynow_transport.initiate_ecocash(**args)
    except Exception:
        # A crash before this update leaves "sending"; stale sends can be marked
        # unknown for tracing, never silently restarted.
        with transaction.atomic():
            current = OnlinePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
            if current.initiation_state == "sending":
                current.initiation_state = "unknown"
                current.save(update_fields=["initiation_state", "updated_at"])
        raise

    with transaction.atomic():
        current = OnlinePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        if current.initiation_state not in ("sending", "unknown"):
            raise InitiationStateError("The attempt changed while the provider was responding.")
        current.initiation_state = "awaiting"
        current.poll_url = result["poll_url"]
        current.instructions = result["instructions"]
        current.save(update_fields=["initiation_state", "poll_url", "instructions", "updated_at"])
        return current


def mark_stale_send_unknown(*, attempt_id, now=None):
    """Flag a possibly interrupted send for tracing after a conservative delay."""
    with transaction.atomic():
        attempt = OnlinePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        current_time = now or timezone.now()
        if (attempt.initiation_state != "sending" or not attempt.initiation_started_at
                or attempt.initiation_started_at > current_time - STALE_SEND_AFTER):
            raise InitiationStateError("This attempt is not an interrupted send ready for review.")
        attempt.initiation_state = "unknown"
        attempt.save(update_fields=["initiation_state", "updated_at"])
        return attempt
