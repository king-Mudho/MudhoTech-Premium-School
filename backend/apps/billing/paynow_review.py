"""Permission-scoped list of provider statuses requiring finance review."""
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.views import APIView

from apps.billing.models import OnlinePaymentAttempt, OnlinePaymentReviewEvent
from datetime import timedelta

from apps.billing.services.paynow_initiation import STALE_SEND_AFTER

# An EcoCash prompt expires within minutes. An attempt still awaiting an outcome
# after this long has probably lost its callback, and it blocks the learner's
# next online payment, so finance needs to see it (BR-BIL-024).
AWAITING_REVIEW_AFTER = timedelta(minutes=30)
from apps.core.pagination import DefaultPagination
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals


class PaynowReviewItemSerializer(serializers.Serializer):
    reference = serializers.UUIDField()
    learner = serializers.CharField()
    admission_no = serializers.CharField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=4)
    currency = serializers.CharField()
    status = serializers.CharField()
    receipt = serializers.CharField(allow_null=True)
    requires_review = serializers.BooleanField()
    review_reason = serializers.CharField()
    initiation_state = serializers.CharField()
    initiation_started_at = serializers.DateTimeField(allow_null=True)
    last_review_status = serializers.CharField(allow_null=True)
    last_review_at = serializers.DateTimeField(allow_null=True)
    last_provider_reference = serializers.CharField(allow_blank=True, allow_null=True)


class PaynowReviewPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    total_pages = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = PaynowReviewItemSerializer(many=True)


class PaynowReviewQueueView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "billing.payment"
    permission_action_map = {"get": "view"}

    @extend_schema(responses=PaynowReviewPageSerializer)
    def get(self, request):
        latest = OnlinePaymentReviewEvent.objects.filter(attempt_id=OuterRef("pk")).order_by("-recorded_at", "-pk")
        stale_before = timezone.now() - STALE_SEND_AFTER
        uncertain = (Q(status="pending", initiation_state="unknown")
                     | Q(status="pending", initiation_state="sending", initiation_started_at__lte=stale_before)
                     | Q(status="pending", initiation_state="ready", client_request_id__isnull=False, created_at__lte=stale_before)
                     | Q(status="pending", initiation_state="awaiting",
                         initiation_started_at__lte=timezone.now() - AWAITING_REVIEW_AFTER))
        queryset = (OnlinePaymentAttempt.objects.filter(
                        Q(requires_review=True) | Q(status="confirmed", payment__isnull=True) | uncertain)
                    .select_related("learner", "payment")
                    .annotate(last_review_status=Subquery(latest.values("provider_status")[:1]),
                              last_review_at=Subquery(latest.values("recorded_at")[:1]),
                              last_provider_reference=Subquery(latest.values("provider_reference")[:1]))
                    .order_by("-updated_at", "-id"))
        search = request.query_params.get("search", "").strip()[:100]
        if search:
            queryset = queryset.filter(
                Q(learner__first_name__icontains=search) | Q(learner__last_name__icontains=search)
                | Q(learner__admission_no__icontains=search) | Q(payment__number__icontains=search)
                | Q(last_provider_reference__icontains=search) | Q(provider_reference__icontains=search)
                | Q(reference__icontains=search)
            )
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        rows = []
        for attempt in page:
            reason = ("adverse_status" if attempt.requires_review else
                      "receipt_pending" if attempt.status == "confirmed" else
                      "not_started" if attempt.initiation_state == "ready" else "provider_outcome_unknown")
            rows.append({
                "reference": str(attempt.reference), "learner": attempt.learner.full_name,
                "admission_no": attempt.learner.admission_no, "amount": attempt.amount,
                "currency": attempt.currency_code, "status": attempt.status,
                "receipt": attempt.payment.number if attempt.payment_id else None,
                "requires_review": attempt.requires_review,
                "review_reason": reason,
                "initiation_state": attempt.initiation_state,
                "initiation_started_at": attempt.initiation_started_at,
                "last_review_status": attempt.last_review_status,
                "last_review_at": attempt.last_review_at,
                "last_provider_reference": attempt.last_provider_reference or attempt.provider_reference,
            })
        return paginator.get_paginated_response(stringify_decimals(rows))
