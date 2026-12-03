"""Disabled-by-default Paynow callback receiver and optional settlement."""
from django.conf import settings
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.services import paynow_transport
from apps.billing.services.paynow_checkout_protocol import _validated_poll_url, verify_signed_fields
from apps.billing.services.paynow_reconciliation import accept_callback, confirm_status, post_confirmed
from apps.billing.services.paynow_transport import PaynowTransportError
from apps.billing.services.paynow_verification import PaynowVerificationError, verify_status_response

MAX_CALLBACK_BYTES = 16384


class PaynowCallbackView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Receive a signed Paynow callback when enabled",
        request={"application/x-www-form-urlencoded": OpenApiTypes.OBJECT},
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT,
                   413: OpenApiTypes.OBJECT, 503: OpenApiTypes.OBJECT},
    )
    def post(self, request):
        if not settings.PAYNOW_CALLBACK_ENABLED or not settings.PAYNOW_INTEGRATION_KEY:
            return Response({"detail": "Payment callback is unavailable."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        content_type = request.META.get("CONTENT_TYPE", "").split(";", 1)[0].strip().lower()
        if content_type != "application/x-www-form-urlencoded":
            return Response({"detail": "Invalid callback."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            # Read at most one byte beyond the protocol limit; do not parse the
            # form first, because signature verification depends on field order.
            body = request._request.read(MAX_CALLBACK_BYTES + 1)
            if len(body) > MAX_CALLBACK_BYTES:
                return Response({"detail": "Callback is too large."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
            response_body = body.decode("utf-8", errors="strict")
            attempt = accept_callback(response_body=response_body,
                                      integration_key=settings.PAYNOW_INTEGRATION_KEY)
            verified = verify_status_response(response_body, integration_key=settings.PAYNOW_INTEGRATION_KEY,
                                              expected_reference=str(attempt.reference), expected_amount=attempt.amount)
        except (UnicodeError, PaynowVerificationError, ValueError):
            return Response({"detail": "Invalid callback."}, status=status.HTTP_400_BAD_REQUEST)
        if attempt.requires_review:
            # Do not treat a dispute or refund as a paid callback. The verified
            # event is persisted for staff reconciliation; no reversal is guessed.
            return Response({"detail": "Payment requires financial review."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if settings.PAYNOW_SETTLEMENT_ENABLED and verified["paid"] and attempt.status in ("confirmed", "posted"):
            try:
                # Confirm the signed callback against an independently polled,
                # signed status before issuing any receipt. The callback's URL
                # is itself signed and is restricted to Paynow's HTTPS endpoint.
                fields = verify_signed_fields(response_body, integration_key=settings.PAYNOW_INTEGRATION_KEY)
                poll_url = _validated_poll_url(fields.get("pollurl") or attempt.poll_url)
                polled, polled_body = paynow_transport._poll_with_body(
                    poll_url=poll_url, integration_key=settings.PAYNOW_INTEGRATION_KEY,
                    expected_reference=str(attempt.reference), expected_amount=attempt.amount,
                )
                if polled["provider_reference"] != verified["provider_reference"]:
                    raise ValueError("Provider references do not match")
                latest = confirm_status(attempt_id=attempt.pk, response_body=polled_body,
                                        integration_key=settings.PAYNOW_INTEGRATION_KEY)
                if not polled["paid"] or latest.requires_review:
                    raise ValueError("Provider status requires reconciliation")
                post_confirmed(attempt_id=attempt.pk, merchant_currency=settings.PAYNOW_MERCHANT_CURRENCY)
            except (ValueError, PaynowTransportError):
                # The verified confirmation remains durable. A configuration or
                # currency problem must be resolved before a provider retry posts it.
                return Response({"detail": "Payment confirmation needs reconciliation."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response({"status": "accepted"})
