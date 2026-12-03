"""Mocked transport tests. No calls are made to Paynow or a real wallet."""
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from uuid import UUID

import pytest

from apps.billing.services.paynow_checkout_protocol import sign_fields
from apps.billing.services.paynow_transport import (
    PaynowTransportError, _NoRedirects, initiate_ecocash, poll_status, trace_status,
)
from apps.billing.services.paynow_verification import PaynowVerificationError

KEY = "MixedCase-TestKey"
REF = UUID("c500bdca-3642-42b6-a957-759129b978d0")
POLL = "https://www.paynow.co.zw/Interface/CheckPayment/?guid=9f24be04-f4a6-4dff-8ab5-455263ba7b6b"


class FakeResponse:
    def __init__(self, body, status=200):
        self.body = body
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit):
        return self.body[:limit]


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def signed(pairs):
    return urlencode([*pairs, ("hash", sign_fields(pairs, KEY))]).encode()


def initiate(opener):
    return initiate_ecocash(opener=opener, integration_id="1234", integration_key=KEY,
                            reference=REF, amount=Decimal("12.30"),
                            result_url="https://school.example/result",
                            return_url="https://school.example/portal",
                            auth_email="guardian@example.com", phone="0771111111")


def test_initiation_posts_once_and_authenticates_response():
    opener = FakeOpener(FakeResponse(signed([("status", "Ok"), ("pollurl", POLL)])))
    assert initiate(opener)["poll_url"] == POLL
    request, timeout = opener.requests[0]
    assert len(opener.requests) == 1
    assert request.full_url == "https://www.paynow.co.zw/interface/remotetransaction"
    assert request.method == "POST"
    assert timeout == 10


def test_poll_posts_to_validated_url_and_requires_matching_signed_status():
    fields = [("reference", str(REF)), ("paynowreference", "SYNTHETIC"),
              ("amount", "12.30"), ("status", "Paid"), ("pollurl", POLL)]
    opener = FakeOpener(FakeResponse(signed(fields)))
    result = poll_status(poll_url=POLL, integration_key=KEY, expected_reference=str(REF),
                         expected_amount=Decimal("12.30"), opener=opener)
    assert result["paid"] is True
    assert opener.requests[0][0].data == b""
    with pytest.raises(PaynowVerificationError):
        poll_status(poll_url=POLL, integration_key=KEY, expected_reference=str(REF),
                    expected_amount=Decimal("12.31"), opener=opener)


@pytest.mark.parametrize("response", [
    URLError("offline"), TimeoutError(), HTTPError(POLL, 302, "redirect", {}, None),
    FakeResponse(b"x" * 16385), FakeResponse(b"\xff"), FakeResponse(b"", status=500),
])
def test_failed_or_ambiguous_initiation_is_not_retried(response):
    opener = FakeOpener(response)
    with pytest.raises(PaynowTransportError):
        initiate(opener)
    assert len(opener.requests) == 1


def test_untrusted_poll_url_is_rejected_without_a_network_request():
    opener = FakeOpener(FakeResponse(b""))
    with pytest.raises(PaynowVerificationError):
        poll_status(poll_url="https://evil.example/", integration_key=KEY,
                    expected_reference=str(REF), expected_amount=Decimal("12.30"), opener=opener)
    assert opener.requests == []


def test_redirect_handler_never_follows_provider_redirects():
    assert _NoRedirects().redirect_request(None, None, 302, "Found", {}, "https://evil.example/") is None


def test_trace_uses_the_original_attempt_and_checks_signed_not_found():
    from urllib.parse import parse_qs

    opener = FakeOpener(FakeResponse(signed([("status", "NotFound")])))
    result = trace_status(integration_id="1234", integration_key=KEY, reference=REF,
                          expected_amount=Decimal("12.30"), opener=opener)
    assert result == {"found": False}
    request = opener.requests[0][0]
    assert request.full_url == "https://www.paynow.co.zw/interface/trace"
    assert parse_qs(request.data.decode())["merchanttrace"] == [REF.hex]
    unsigned = FakeOpener(FakeResponse(b"status=NotFound"))
    with pytest.raises(PaynowVerificationError):
        trace_status(integration_id="1234", integration_key=KEY, reference=REF,
                     expected_amount=Decimal("12.30"), opener=unsigned)


def test_trace_found_requires_matching_reference_and_amount():
    fields = [("reference", str(REF)), ("paynowreference", "SYNTHETIC"),
              ("amount", "12.30"), ("status", "Paid"), ("pollurl", POLL)]
    opener = FakeOpener(FakeResponse(signed(fields)))
    result = trace_status(integration_id="1234", integration_key=KEY, reference=REF,
                          expected_amount=Decimal("12.30"), opener=opener)
    assert result["found"] is True and result["status"]["paid"] is True
    assert result["status"]["poll_url"] == POLL
    with pytest.raises(PaynowVerificationError):
        trace_status(integration_id="1234", integration_key=KEY, reference=REF,
                     expected_amount=Decimal("12.31"), opener=opener)


def test_trace_does_not_return_an_untrusted_polling_url():
    fields = [("reference", str(REF)), ("paynowreference", "SYNTHETIC"),
              ("amount", "12.30"), ("status", "Paid"), ("pollurl", "https://evil.example/")]
    with pytest.raises(PaynowVerificationError):
        trace_status(integration_id="1234", integration_key=KEY, reference=REF,
                     expected_amount=Decimal("12.30"), opener=FakeOpener(FakeResponse(signed(fields))))
