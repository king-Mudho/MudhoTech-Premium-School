"""Disabled-by-default guardian checkout using durable Paynow attempts."""
import hashlib
import hmac
import json
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiParameter, extend_schema

from apps.billing.models import OnlinePaymentAttempt
from apps.billing.services.invoicing_service import learner_statement
from apps.billing.services.paynow_checkout_protocol import build_ecocash_request
from apps.billing.services.paynow_currency import lock_matching_base_currency
from apps.billing.services.paynow_initiation import initiate_attempt, InitiationStateError
from apps.billing.services.paynow_transport import PaynowTransportError
from apps.billing.services.paynow_verification import PaynowVerificationError
from apps.core.exceptions import build_error
from apps.learners.models import Learner


class CheckoutSerializer(serializers.Serializer):
    learner = serializers.IntegerField(min_value=1)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    phone = serializers.RegexField(regex=r"^(?:0[0-9]{9}|263[0-9]{9})$")
    email = serializers.EmailField(max_length=254)
    request_id = serializers.UUIDField()

    def validate_amount(self, value):
        if not isinstance(self.initial_data.get("amount"), str):
            raise serializers.ValidationError("Enter the amount as a decimal string.")
        return value


def _guardian_learner(user, learner_id):
    if user.user_type != "guardian":
        raise Http404
    learner = Learner.objects.filter(pk=learner_id, is_active=True,
        guardians__user=user, guardians__is_active=True).first()
    if learner is None:
        raise Http404
    return learner


def _fingerprint(data):
    material = json.dumps({"learner": data["learner"], "amount": f'{data["amount"]:.2f}',
                           "phone": data["phone"], "email": data["email"]},
                          sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(settings.SECRET_KEY.encode(), material, hashlib.sha256).hexdigest()


def _public_attempt(attempt):
    return {"reference": str(attempt.reference), "amount": str(attempt.amount),
            "currency": attempt.currency_code, "status": attempt.status,
            "initiation_state": attempt.initiation_state, "requires_review": attempt.requires_review,
            "request_id": str(attempt.client_request_id) if attempt.client_request_id else None,
            "instructions": attempt.instructions if attempt.initiation_state == "awaiting" else ""}


def _available():
    return bool(settings.PAYNOW_CHECKOUT_ENABLED and settings.PAYNOW_CALLBACK_ENABLED
                and settings.PAYNOW_SETTLEMENT_ENABLED and settings.PAYNOW_INTEGRATION_ID
                and settings.PAYNOW_INTEGRATION_KEY and settings.PAYNOW_MERCHANT_CURRENCY
                and settings.PAYNOW_RESULT_URL and settings.PAYNOW_RETURN_URL)


class GuardianPaynowCheckoutView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "paynow_checkout"

    @extend_schema(operation_id="guardian_paynow_attempt_list", summary="List your recent attempts for a linked learner",
                   parameters=[OpenApiParameter("learner", int, required=True)], responses={200: dict, 404: dict})
    def get(self, request):
        try:
            learner_id = int(request.query_params.get("learner", ""))
        except (TypeError, ValueError):
            raise Http404
        learner = _guardian_learner(request.user, learner_id)
        attempts = OnlinePaymentAttempt.objects.filter(learner=learner, created_by=request.user,
            client_request_id__isnull=False).order_by("-created_at", "-id")[:20]
        return Response({"available": _available(), "results": [_public_attempt(attempt) for attempt in attempts]})

    @extend_schema(summary="Start a linked guardian's EcoCash attempt", request=CheckoutSerializer, responses={200: dict, 202: dict, 400: dict, 404: dict, 409: dict, 503: dict})
    def post(self, request):
        if not _available():
            return build_error("checkout_unavailable", "Online payment is not available.", status_code=503)
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        learner = _guardian_learner(request.user, data["learner"])
        try:
            # Validate all local input before reserving a durable attempt.
            build_ecocash_request(integration_id=settings.PAYNOW_INTEGRATION_ID,
                integration_key=settings.PAYNOW_INTEGRATION_KEY, reference=data["request_id"], amount=data["amount"],
                result_url=settings.PAYNOW_RESULT_URL, return_url=settings.PAYNOW_RETURN_URL,
                auth_email=data["email"], phone=data["phone"])
        except (PaynowVerificationError, ValueError):
            return build_error("checkout_unavailable", "Online payment configuration is unavailable.", status_code=503)
        fingerprint = _fingerprint(data)
        try:
            with transaction.atomic():
                # The existing currency lock serializes reservations before
                # the per-learner lock, including same-key requests.
                lock_matching_base_currency(settings.PAYNOW_MERCHANT_CURRENCY)
                learner = Learner.objects.select_for_update().filter(pk=learner.pk, is_active=True).first()
                if learner is None:
                    raise Http404
                _guardian_learner(request.user, learner.pk)
                attempt = OnlinePaymentAttempt.objects.filter(created_by=request.user, client_request_id=data["request_id"]).first()
                if attempt:
                    if not hmac.compare_digest(attempt.request_fingerprint, fingerprint):
                        return build_error("request_conflict", "This payment request was already used with different details.", status_code=409)
                else:
                    unresolved = OnlinePaymentAttempt.objects.filter(learner=learner).filter(
                        Q(requires_review=True) | Q(status="confirmed", payment__isnull=True)
                        | Q(status="pending", initiation_state__in=("ready", "sending", "unknown", "awaiting"))).exists()
                    if unresolved:
                        return build_error("payment_pending", "An earlier payment needs confirmation or staff review before another can be started.", status_code=409)
                    statement = learner_statement(learner=learner)
                    due = max(Decimal("0"), statement["balance"] - statement["unallocated_credit"])
                    if data["amount"] > due:
                        return build_error("amount_exceeds_balance", "The amount exceeds the current balance after available credit.", status_code=409)
                    attempt = OnlinePaymentAttempt.objects.create(learner=learner, amount=data["amount"],
                        currency_code=settings.PAYNOW_MERCHANT_CURRENCY, created_by=request.user, updated_by=request.user,
                        client_request_id=data["request_id"], request_fingerprint=fingerprint)
        except ValueError:
            return build_error("checkout_unavailable", "Online payment configuration is unavailable.", status_code=503)

        if attempt.status == "pending" and attempt.initiation_state == "ready":
            try:
                attempt = initiate_attempt(attempt_id=attempt.pk, merchant_currency=settings.PAYNOW_MERCHANT_CURRENCY,
                    integration_id=settings.PAYNOW_INTEGRATION_ID, integration_key=settings.PAYNOW_INTEGRATION_KEY,
                    result_url=settings.PAYNOW_RESULT_URL, return_url=settings.PAYNOW_RETURN_URL,
                    auth_email=data["email"], phone=data["phone"])
            except (InitiationStateError, PaynowTransportError, PaynowVerificationError):
                # A send may have reached the provider. Return the original
                # attempt; never start a replacement automatically.
                attempt.refresh_from_db()
            except ValueError:
                # Configuration may change between reservation and sending.
                # The saved request ID remains safe to retry with the same data.
                return build_error("checkout_unavailable", "Online payment configuration is unavailable. Check the existing attempt before retrying.", status_code=503)
        return Response(_public_attempt(attempt), status=status.HTTP_202_ACCEPTED)


class GuardianPaynowAttemptView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(operation_id="guardian_paynow_attempt_retrieve", summary="Read the status of your linked learner's payment attempt", responses={200: dict, 404: dict})
    def get(self, request, reference):
        if request.user.user_type != "guardian":
            raise Http404
        attempt = OnlinePaymentAttempt.objects.filter(reference=reference, created_by=request.user).select_related("learner").first()
        if not attempt:
            raise Http404
        _guardian_learner(request.user, attempt.learner_id)
        return Response(_public_attempt(attempt))
