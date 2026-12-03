"""Offline protocol checks; these do not contact the payment provider."""
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode
from uuid import UUID

import pytest

from apps.billing.services.paynow_checkout_protocol import (
    build_ecocash_request, sign_fields, verify_ecocash_initiation,
)
from apps.billing.services.paynow_verification import PaynowVerificationError


KEY = "MixedCase-TestKey"
REFERENCE = UUID("c500bdca-3642-42b6-a957-759129b978d0")
POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"


def signed_response(pairs):
    return urlencode([*pairs, ("hash", sign_fields(pairs, KEY))])


def test_signing_matches_paynow_published_vector():
    fields = [
        ("id", "1201"), ("reference", "TEST REF"), ("amount", "99.99"),
        ("additionalinfo", "A test ticket transaction"),
        ("returnurl", "http://www.google.com/search?q=returnurl"),
        ("resulturl", "http://www.google.com/search?q=resulturl"), ("status", "Message"),
    ]
    assert sign_fields(fields, "3e9fed89-60e1-4ce5-ab6e-6b1eb2d4f977") == (
        "2A033FC38798D913D42ECB786B9B19645ADEDBDE788862032F1BD82CF3B92DEF"
        "84F316385D5B40DBB35F1A4FD7D5BFE73835174136463CDD48C9366B0749C689"
    )


def request(**overrides):
    args = dict(integration_id="1234", integration_key=KEY, reference=REFERENCE,
                amount=Decimal("12.30"), result_url="https://school.example/paynow/result",
                return_url="https://school.example/portal", auth_email="guardian@example.com",
                phone="0771111111")
    args.update(overrides)
    return build_ecocash_request(**args)


def test_request_preserves_exact_amount_and_recoverable_trace():
    pairs = parse_qsl(request(), keep_blank_values=True)
    fields = dict(pairs)
    assert fields["amount"] == "12.30"
    assert fields["reference"] == str(REFERENCE)
    assert fields["merchanttrace"] == REFERENCE.hex
    assert fields["method"] == "ecocash"
    assert fields["hash"] == sign_fields(pairs[:-1], KEY)


@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-1"), Decimal("0.001"), Decimal("NaN"), 1.0, True])
def test_request_rejects_inexact_or_invalid_amounts(amount):
    with pytest.raises(PaynowVerificationError):
        request(amount=amount)


@pytest.mark.parametrize("overrides", [
    {"result_url": "http://school.example/result"},
    {"return_url": "https://user:password@school.example/portal"},
    {"phone": "077-111-1111"}, {"auth_email": "not-an-email"},
    {"reference": "not-a-uuid"}, {"integration_id": "abc"},
])
def test_request_rejects_invalid_inputs(overrides):
    with pytest.raises(PaynowVerificationError):
        request(**overrides)


def test_signed_initiation_is_verified_before_exposing_instructions():
    result = verify_ecocash_initiation(signed_response([
        ("Status", "Ok"), ("PollUrl", POLL), ("Instructions", "Approve on your phone")
    ]), integration_key=KEY)
    assert result == {"poll_url": POLL, "instructions": "Approve on your phone"}


def test_tampered_unsigned_and_duplicate_fields_are_rejected():
    body = signed_response([("status", "Ok"), ("pollurl", POLL)])
    for bad in (body.replace("status=Ok", "status=Error"), "status=Ok", body + "&STATUS=Ok"):
        with pytest.raises(PaynowVerificationError):
            verify_ecocash_initiation(bad, integration_key=KEY)


def test_malformed_encoded_field_and_duplicate_outbound_fields_are_rejected():
    with pytest.raises(PaynowVerificationError):
        verify_ecocash_initiation("status=%ZZ", integration_key=KEY)
    with pytest.raises(PaynowVerificationError):
        sign_fields([("id", "1"), ("ID", "2")], KEY)


@pytest.mark.parametrize("url", [
    "http://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b",
    "https://www.paynow.co.zw.evil.example/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b",
    "https://www.paynow.co.zw@evil.example/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b",
    "https://www.paynow.co.zw:444/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b",
    "https://www.paynow.co.zw/other?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b",
    "https://www.paynow.co.zw/Interface/CheckPayment/?guid=invalid",
])
def test_even_signed_untrusted_poll_urls_are_rejected(url):
    with pytest.raises(PaynowVerificationError):
        verify_ecocash_initiation(signed_response([("status", "Ok"), ("pollurl", url)]), integration_key=KEY)
