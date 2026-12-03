import hashlib
from decimal import Decimal
from urllib.parse import urlencode

import pytest

from apps.billing.services.paynow_verification import PaynowVerificationError, verify_status_response


def signed_response(reference="attempt-1", amount="123.4500", status="Paid", key="example-key"):
    fields = [("reference", reference), ("amount", amount), ("paynowreference", "provider-1"), ("status", status)]
    signature = hashlib.sha512(("".join(value for _, value in fields) + key).encode()).hexdigest().upper()
    return urlencode(fields + [("hash", signature)])


def test_valid_signed_response_keeps_decimal_precision():
    result = verify_status_response(signed_response(), integration_key="example-key", expected_reference="attempt-1", expected_amount=Decimal("123.4500"))
    assert result["paid"] is True and result["amount"] == Decimal("123.4500")


def test_integration_key_case_is_preserved():
    body = signed_response(key="MixedCase-Key")
    assert verify_status_response(body, integration_key="MixedCase-Key", expected_reference="attempt-1", expected_amount="123.45")["paid"]
    with pytest.raises(PaynowVerificationError):
        verify_status_response(body, integration_key="mixedcase-key", expected_reference="attempt-1", expected_amount="123.45")


@pytest.mark.parametrize("status", ["Created", "Cancelled", "Failed"])
def test_non_paid_status_does_not_claim_payment(status):
    assert not verify_status_response(signed_response(status=status), integration_key="example-key", expected_reference="attempt-1", expected_amount="123.45")["paid"]


@pytest.mark.parametrize("body,reference,amount", [
    (signed_response(), "another-attempt", "123.45"),
    (signed_response(), "attempt-1", "123.46"),
    (signed_response().replace("Paid", "Cancelled"), "attempt-1", "123.45"),
    (signed_response() + "&amount=123.45", "attempt-1", "123.45"),
    ("reference=attempt-1&amount=123.45&status=Paid", "attempt-1", "123.45"),
])
def test_mismatched_tampered_or_ambiguous_responses_are_rejected(body, reference, amount):
    with pytest.raises(PaynowVerificationError):
        verify_status_response(body, integration_key="example-key", expected_reference=reference, expected_amount=amount)
