"""Internal, verified recovery of Paynow attempts; not an API or settlement job."""
from django.db import transaction

from apps.billing.models import OnlinePaymentAttempt
from apps.billing.services import paynow_transport
from apps.billing.services.paynow_initiation import InitiationStateError
from apps.billing.services.paynow_reconciliation import confirm_status


def trace_attempt(*, attempt_id, integration_id, integration_key):
    """Trace the original attempt and persist a verified paid status if found.

    A missing trace remains unresolved; it is never automatically resent. This
    function does not issue a receipt or allocate funds. A caller must enforce
    its own access and merchant-currency rules before using it.
    """
    attempt = OnlinePaymentAttempt.objects.get(pk=attempt_id)
    if attempt.initiation_state not in ("sending", "unknown", "awaiting"):
        raise InitiationStateError("This payment attempt has not been started.")
    result, signed_body = paynow_transport._trace_with_body(
        integration_id=integration_id, integration_key=integration_key,
        reference=attempt.reference, expected_amount=attempt.amount,
    )
    if not result["found"]:
        return {"found": False, "confirmed": False}

    verified = result["status"]
    # Re-verify under the attempt lock, including adverse statuses that require
    # financial review rather than an automatic reversal.
    confirmed = confirm_status(attempt_id=attempt_id, response_body=signed_body, integration_key=integration_key)
    poll_url = verified.get("poll_url")
    if poll_url:
        with transaction.atomic():
            current = OnlinePaymentAttempt.objects.select_for_update().get(pk=attempt_id)
            if current.initiation_state in ("sending", "unknown"):
                current.initiation_state = "awaiting"
                current.poll_url = poll_url
                current.save(update_fields=["initiation_state", "poll_url", "updated_at"])
    return {"found": True, "confirmed": confirmed.status in ("confirmed", "posted") and not confirmed.requires_review,
            "requires_review": confirmed.requires_review, "provider_status": verified["status"]}


def poll_attempt(*, attempt_id, integration_key):
    """Poll a previously saved provider URL and persist verified confirmation."""
    attempt = OnlinePaymentAttempt.objects.get(pk=attempt_id)
    if attempt.initiation_state != "awaiting" or not attempt.poll_url:
        raise InitiationStateError("This payment attempt has no verified polling URL.")
    verified, signed_body = paynow_transport._poll_with_body(
        poll_url=attempt.poll_url, integration_key=integration_key,
        expected_reference=str(attempt.reference), expected_amount=attempt.amount,
    )
    confirmed = confirm_status(attempt_id=attempt_id, response_body=signed_body, integration_key=integration_key)
    return {"confirmed": confirmed.status in ("confirmed", "posted") and not confirmed.requires_review,
            "requires_review": confirmed.requires_review, "provider_status": verified["status"]}
