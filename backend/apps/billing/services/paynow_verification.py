"""Paynow response verification primitives; not connected to live payments.

The provider's signature is sensitive to field order. Preserve the response's
original order and do not infer payment from a redirect or an unsigned status.
"""
import hashlib
import hmac
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl


class PaynowVerificationError(ValueError):
    pass


def verify_status_response(body, *, integration_key, expected_reference, expected_amount):
    """Verify a signed poll response and bind it to the expected transaction.

    This is a protocol building block only. Callers still need durable payment
    attempts, authenticated poll URLs, idempotent settlement and reconciliation.
    """
    if not integration_key or not isinstance(body, str) or len(body) > 16384:
        raise PaynowVerificationError("Invalid provider response or configuration")
    try:
        pairs = parse_qsl(body, keep_blank_values=True, strict_parsing=True, max_num_fields=50)
    except ValueError as exc:
        raise PaynowVerificationError("Malformed provider response") from exc
    keys = [key.lower() for key, _ in pairs]
    if len(keys) != len(set(keys)) or keys.count("hash") != 1:
        raise PaynowVerificationError("Ambiguous or unsigned provider response")
    fields = {key.lower(): value for key, value in pairs}
    signature = fields["hash"]
    if len(signature) != 128 or any(ch not in "0123456789abcdefABCDEF" for ch in signature):
        raise PaynowVerificationError("Invalid provider signature")
    # Paynow specifies appending the integration key as supplied, preserving case.
    material = "".join(value for key, value in pairs if key.lower() != "hash") + integration_key
    expected_hash = hashlib.sha512(material.encode("utf-8")).hexdigest().upper()
    if not hmac.compare_digest(signature.upper(), expected_hash):
        raise PaynowVerificationError("Provider signature mismatch")
    if not expected_reference or fields.get("reference") != expected_reference:
        raise PaynowVerificationError("Provider reference mismatch")
    if isinstance(expected_amount, (float, bool)):
        raise PaynowVerificationError("Expected amount must be an exact decimal")
    try:
        amount = Decimal(fields["amount"])
        expected = Decimal(expected_amount)
    except (KeyError, InvalidOperation, TypeError, ValueError) as exc:
        raise PaynowVerificationError("Invalid provider amount") from exc
    if not amount.is_finite() or not expected.is_finite() or amount <= 0 or amount != expected:
        raise PaynowVerificationError("Provider amount mismatch")
    if not fields.get("status", "").strip() or not fields.get("paynowreference", "").strip():
        raise PaynowVerificationError("Incomplete provider status")
    return {"status": fields["status"], "reference": fields["reference"],
            "provider_reference": fields["paynowreference"], "amount": amount,
            "paid": fields["status"].strip().lower() in {"paid", "awaiting delivery", "delivered"}}
