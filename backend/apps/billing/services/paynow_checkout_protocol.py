"""Paynow Express Checkout protocol primitives; no network calls or checkout UI.

Do not enable payments on the strength of these helpers alone. Successful
initiation is not proof of payment, and polling and settlement require independent
signature, reference, amount, currency and idempotency checks.
"""
import hashlib
import hmac
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlencode, urlsplit
from uuid import UUID

from apps.billing.services.paynow_verification import PaynowVerificationError


def sign_fields(pairs, integration_key):
    """Sign ordered, unencoded field values using the key exactly as supplied."""
    pairs = list(pairs)
    if not isinstance(integration_key, str) or not integration_key:
        raise PaynowVerificationError("Missing provider integration key")
    if any(not isinstance(key, str) or not isinstance(value, str) for key, value in pairs):
        raise PaynowVerificationError("Provider fields must be text")
    if len({key.lower() for key, _ in pairs}) != len(pairs):
        raise PaynowVerificationError("Duplicate provider fields")
    if any(key.lower() == "hash" for key, _ in pairs):
        raise PaynowVerificationError("Fields must not contain a signature")
    material = "".join(value for _, value in pairs) + integration_key
    return hashlib.sha512(material.encode("utf-8")).hexdigest().upper()


def validate_exact_amount(amount):
    """Return a positive, exact amount that Paynow can express in cents."""
    if isinstance(amount, (float, bool)):
        raise PaynowVerificationError("Amount must be an exact decimal")
    try:
        value = Decimal(amount)
        if not value.is_finite() or value <= 0 or value > Decimal("999999999999.99") or value.quantize(Decimal("0.01")) != value:
            raise PaynowVerificationError("Amount must be positive and in whole cents")
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaynowVerificationError("Invalid payment amount") from exc
    return value


def build_ecocash_request(*, integration_id, integration_key, reference, amount,
                          result_url, return_url, auth_email, phone):
    """Build a signed form body for an existing UUID payment attempt.

    The merchant trace is the 32-character UUID hex representation, allowing a
    timeout to be investigated without creating a second payment attempt.
    """
    if not isinstance(integration_id, str) or not re.fullmatch(r"[0-9]{1,20}", integration_id):
        raise PaynowVerificationError("Invalid provider integration ID")
    try:
        attempt_id = UUID(str(reference))
    except (ValueError, TypeError, AttributeError) as exc:
        raise PaynowVerificationError("Invalid payment reference") from exc
    value = validate_exact_amount(amount)
    for url in (result_url, return_url):
        try:
            parts = urlsplit(url)
            if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None or parts.fragment or parts.port not in (None, 443):
                raise PaynowVerificationError("Payment callback URLs must be HTTPS")
        except (TypeError, ValueError) as exc:
            raise PaynowVerificationError("Invalid payment callback URL") from exc
    if not isinstance(auth_email, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", auth_email) or len(auth_email) > 254:
        raise PaynowVerificationError("A valid payer email is required")
    if not isinstance(phone, str) or not re.fullmatch(r"(?:0[0-9]{9}|263[0-9]{9})", phone):
        raise PaynowVerificationError("Invalid mobile money number")
    pairs = [
        ("id", integration_id), ("reference", str(attempt_id)),
        ("amount", f"{value:.2f}"), ("returnurl", return_url),
        ("resulturl", result_url), ("authemail", auth_email),
        ("phone", phone), ("method", "ecocash"),
        ("merchanttrace", attempt_id.hex), ("status", "Message"),
    ]
    return urlencode([*pairs, ("hash", sign_fields(pairs, integration_key))])


def build_trace_request(*, integration_id, integration_key, reference):
    """Construct a signed trace request for the original attempt."""
    if not isinstance(integration_id, str) or not re.fullmatch(r"[0-9]{1,20}", integration_id):
        raise PaynowVerificationError("Invalid provider integration ID")
    try:
        trace = UUID(str(reference)).hex
    except (ValueError, TypeError, AttributeError) as exc:
        raise PaynowVerificationError("Invalid payment reference") from exc
    pairs = [("id", integration_id), ("merchanttrace", trace), ("status", "Message")]
    return urlencode([*pairs, ("hash", sign_fields(pairs, integration_key))])


def _validated_poll_url(value):
    """Accept only the documented Paynow HTTPS polling endpoint and GUID."""
    if not isinstance(value, str) or len(value) > 2048 or any(ord(ch) < 32 for ch in value):
        raise PaynowVerificationError("Invalid provider polling URL")
    try:
        parts = urlsplit(value)
        if (parts.scheme != "https" or parts.hostname != "www.paynow.co.zw"
                or parts.username is not None or parts.password is not None
                or parts.port not in (None, 443) or parts.fragment
                or parts.path.lower().rstrip("/") != "/interface/checkpayment"):
            raise PaynowVerificationError("Untrusted provider polling URL")
        query = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True, max_num_fields=1)
        if len(query) != 1 or query[0][0].lower() != "guid":
            raise PaynowVerificationError("Invalid provider polling URL")
        UUID(query[0][1])
    except (ValueError, TypeError) as exc:
        raise PaynowVerificationError("Invalid provider polling URL") from exc
    return value


def verify_signed_fields(body, *, integration_key):
    """Verify an ordered provider message and return its case-folded fields."""
    if not isinstance(body, str) or len(body) > 16384 or re.search(r"%(?![0-9a-fA-F]{2})", body):
        raise PaynowVerificationError("Invalid provider response")
    try:
        pairs = parse_qsl(body, keep_blank_values=True, strict_parsing=True, max_num_fields=50, errors="strict")
    except (ValueError, UnicodeError) as exc:
        raise PaynowVerificationError("Malformed provider response") from exc
    keys = [key.lower() for key, _ in pairs]
    if len(keys) != len(set(keys)) or keys.count("hash") != 1:
        raise PaynowVerificationError("Ambiguous or unsigned provider response")
    fields = {key.lower(): value for key, value in pairs}
    signature = fields["hash"]
    if not re.fullmatch(r"[0-9a-fA-F]{128}", signature):
        raise PaynowVerificationError("Invalid provider signature")
    expected = sign_fields([(key, value) for key, value in pairs if key.lower() != "hash"], integration_key)
    if not hmac.compare_digest(signature.upper(), expected):
        raise PaynowVerificationError("Provider signature mismatch")
    return fields


def verify_ecocash_initiation(body, *, integration_key):
    """Authenticate a successful initiation and validate its polling target.

    An unsigned error is not trusted as evidence of a final payment outcome.
    """
    fields = verify_signed_fields(body, integration_key=integration_key)
    if fields.get("status", "").lower() != "ok":
        raise PaynowVerificationError("Provider did not confirm initiation")
    poll_url = _validated_poll_url(fields.get("pollurl"))
    instructions = fields.get("instructions", "")
    if len(instructions) > 2000 or any(ord(ch) < 32 and ch not in "\r\n\t" for ch in instructions):
        raise PaynowVerificationError("Invalid provider instructions")
    return {"poll_url": poll_url, "instructions": instructions}
