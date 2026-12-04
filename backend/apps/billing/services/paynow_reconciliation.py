"""Verified Paynow settlement primitives; not exposed as a checkout yet."""
import hashlib
from urllib.parse import parse_qsl
from uuid import UUID

from django.db import IntegrityError, transaction

from apps.billing.models import OnlinePaymentAttempt, OnlinePaymentReviewEvent
from apps.billing.services.paynow_verification import PaynowVerificationError, verify_status_response
from apps.billing.services.paynow_currency import lock_matching_base_currency
from apps.billing.services.paynow_checkout_protocol import validate_exact_amount


def accept_callback(*, response_body, integration_key):
    """Match a callback to a stored attempt, then verify it under a row lock.

    This internal helper is not an HTTP endpoint. A public callback must also
    enforce a body-size limit and be gated by the school's provider settings.
    It never issues a receipt or trusts an unsigned or unmatched status.
    """
    if not isinstance(response_body, str) or len(response_body) > 16384:
        raise PaynowVerificationError("Invalid provider callback")
    try:
        pairs = parse_qsl(response_body, keep_blank_values=True, strict_parsing=True,
                          max_num_fields=50, errors="strict")
        references = [value for key, value in pairs if key.lower() == "reference"]
        if len(references) != 1:
            raise PaynowVerificationError("Invalid provider callback")
        reference = UUID(references[0])
    except (ValueError, UnicodeError, TypeError) as exc:
        raise PaynowVerificationError("Invalid provider callback") from exc
    attempt = OnlinePaymentAttempt.objects.filter(reference=reference).values_list("id", "initiation_state").first()
    if attempt is None or attempt[1] not in ("sending", "unknown", "awaiting"):
        raise PaynowVerificationError("Invalid provider callback")
    return confirm_status(attempt_id=attempt[0], response_body=response_body,
                          integration_key=integration_key)


def confirm_status(*, attempt_id, response_body, integration_key):
    """Persist a signed, matching paid status, independent of receipt posting."""
    with transaction.atomic():
        attempt = OnlinePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
        verified = verify_status_response(response_body, integration_key=integration_key,
            expected_reference=str(attempt.reference), expected_amount=attempt.amount)
        if len(verified["provider_reference"]) > 100:
            raise ValueError("Provider reference is too long for a receipt")
        if attempt.provider_reference and attempt.provider_reference != verified["provider_reference"]:
            raise ValueError("Provider reference differs from the confirmed transaction")
        provider_status = verified["status"].strip().lower()
        adverse = provider_status in {"disputed", "refunded", "reversed", "chargeback"}
        adverse = adverse or (provider_status in {"cancelled", "failed"} and attempt.status in ("confirmed", "posted"))
        # BR-BIL-024: money reported after the attempt was closed is real money,
        # but never posted automatically; finance decides.
        adverse = adverse or (attempt.status == "failed" and verified["paid"])
        if adverse:
            OnlinePaymentReviewEvent.objects.get_or_create(
                attempt=attempt, payload_digest=hashlib.sha256(response_body.encode("utf-8")).hexdigest(),
                defaults={"provider_reference": verified["provider_reference"], "provider_status": provider_status},
            )
            if not attempt.requires_review:
                attempt.requires_review = True
                attempt.save(update_fields=["requires_review", "updated_at"])
            return attempt
        if attempt.requires_review or attempt.status == "failed":
            return attempt
        if provider_status in {"cancelled", "failed"} and attempt.status == "pending":
            # BR-BIL-024: a signed cancelled or failed status ends the attempt
            # without money, so the learner is not blocked from paying again.
            attempt.status = "failed"
            attempt.provider_reference = attempt.provider_reference or verified["provider_reference"]
            try:
                attempt.save(update_fields=["status", "provider_reference", "updated_at"])
            except IntegrityError as exc:
                raise ValueError("Provider reference has already been used") from exc
            return attempt
        if not verified["paid"]:
            return attempt
        attempt.provider_reference = verified["provider_reference"]
        if attempt.status == "pending":
            attempt.status = "confirmed"
        try:
            attempt.save(update_fields=["provider_reference", "status", "updated_at"])
        except IntegrityError as exc:
            raise ValueError("Provider reference has already been used") from exc
        return attempt


def post_confirmed(*, attempt_id, merchant_currency, actor=None):
    """Post once as an unallocated credit, preserving money if balances changed."""
    from apps.billing.services.payment_service import receive_payment
    with transaction.atomic():
        lock_matching_base_currency(merchant_currency)
        attempt = OnlinePaymentAttempt.objects.select_for_update().select_related("learner").get(pk=attempt_id)
        if attempt.requires_review:
            raise ValueError("This payment requires financial review before settlement")
        if attempt.currency_code != merchant_currency:
            raise ValueError("The payment attempt currency does not match the merchant currency")
        validate_exact_amount(attempt.amount)
        if attempt.payment_id:
            return attempt.payment
        if attempt.status != "confirmed" or not attempt.provider_reference:
            raise ValueError("A verified payment is required before posting")
        payment = receive_payment(learner=attempt.learner, amount=attempt.amount, method="mobile_money",
            reference=attempt.provider_reference, note="Verified Paynow payment; awaiting allocation", user=actor)
        attempt.payment = payment
        attempt.status = "posted"
        attempt.save(update_fields=["payment", "status", "updated_at"])
        return payment
