"""Bounded Paynow HTTPS transport, not connected to a checkout endpoint.

An initiation timeout is deliberately reported as uncertain: callers must trace
the existing merchant reference instead of automatically sending a new request.
"""
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from apps.billing.services.paynow_checkout_protocol import (
    _validated_poll_url, build_ecocash_request, build_trace_request,
    verify_ecocash_initiation, verify_signed_fields,
)
from apps.billing.services.paynow_verification import verify_status_response

EXPRESS_URL = "https://www.paynow.co.zw/interface/remotetransaction"
TRACE_URL = "https://www.paynow.co.zw/interface/trace"
MAX_RESPONSE_BYTES = 16384


class PaynowTransportError(RuntimeError):
    """A provider request failed or its outcome is unknown."""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _post_form(url, body, *, opener=None):
    request = Request(url, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/plain, application/x-www-form-urlencoded",
    })
    client = opener or build_opener(_NoRedirects())
    try:
        with client.open(request, timeout=10) as response:
            if response.status != 200:
                raise PaynowTransportError("Provider request did not return success")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError, HTTPException) as exc:
        raise PaynowTransportError("Provider request failed or its outcome is unknown") from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise PaynowTransportError("Provider response exceeds the permitted size")
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise PaynowTransportError("Provider response is not valid UTF-8") from exc


def initiate_ecocash(*, opener=None, **request_data):
    """Send once and authenticate the response; caller persists trace first."""
    body = build_ecocash_request(**request_data).encode("ascii")
    response = _post_form(EXPRESS_URL, body, opener=opener)
    return verify_ecocash_initiation(response, integration_key=request_data["integration_key"])


def _poll_with_body(*, poll_url, integration_key, expected_reference, expected_amount, opener=None):
    url = _validated_poll_url(poll_url)
    response = _post_form(url, b"", opener=opener)
    verified = verify_status_response(response, integration_key=integration_key,
                                      expected_reference=expected_reference,
                                      expected_amount=expected_amount)
    return verified, response


def poll_status(*, poll_url, integration_key, expected_reference, expected_amount, opener=None):
    """Poll only the documented target and authenticate the returned status."""
    verified, _ = _poll_with_body(poll_url=poll_url, integration_key=integration_key,
                                  expected_reference=expected_reference,
                                  expected_amount=expected_amount, opener=opener)
    return verified


def _trace_with_body(*, integration_id, integration_key, reference, expected_amount, opener=None):
    body = build_trace_request(integration_id=integration_id, integration_key=integration_key,
                               reference=reference).encode("ascii")
    response = _post_form(TRACE_URL, body, opener=opener)
    fields = verify_signed_fields(response, integration_key=integration_key)
    if fields.get("status", "").lower() == "notfound":
        return {"found": False}, response
    verified = verify_status_response(response, integration_key=integration_key,
                                      expected_reference=str(reference), expected_amount=expected_amount)
    if fields.get("pollurl"):
        verified["poll_url"] = _validated_poll_url(fields["pollurl"])
    return {"found": True, "status": verified}, response


def trace_status(*, integration_id, integration_key, reference, expected_amount, opener=None):
    """Investigate an uncertain initiation using its original merchant trace."""
    result, _ = _trace_with_body(integration_id=integration_id, integration_key=integration_key,
                                 reference=reference, expected_amount=expected_amount, opener=opener)
    return result
