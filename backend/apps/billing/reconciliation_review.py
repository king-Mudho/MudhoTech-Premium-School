"""Read-only receipt exceptions for accountant investigation."""

from decimal import Decimal

from django.db.models import DecimalField, Exists, F, OuterRef, Q, Sum, Value
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework import serializers
from rest_framework.views import APIView

from apps.billing.models import OnlinePaymentAttempt, Payment, PaymentAllocation, PaymentAllocationEvent
from apps.core.exceptions import build_error
from apps.core.pagination import DefaultPagination
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.finance.models import JournalEntry


class ReceiptExceptionSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    number = serializers.CharField()
    learner = serializers.CharField()
    admission_no = serializers.CharField()
    received_on = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=4)
    allocated_total = serializers.DecimalField(max_digits=18, decimal_places=4)
    deleted_at = serializers.DateTimeField(allow_null=True)
    reasons = serializers.ListField(child=serializers.CharField())


class ReceiptExceptionPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    total_pages = serializers.IntegerField()
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)
    results = ReceiptExceptionSerializer(many=True)


class ReceiptExceptionReviewView(APIView):
    """Flag evidence for review without changing financial records."""

    permission_classes = [HasModulePermission]
    permission_module = "billing.report"

    @extend_schema(summary="Read-only receipt reconciliation exceptions",
                   parameters=[OpenApiParameter("search", str), OpenApiParameter("page", int),
                               OpenApiParameter("page_size", int)],
                   responses={200: ReceiptExceptionPageSerializer})
    def get(self, request):
        if not (request.user.is_superuser or request.user.has_module_action("finance.journal", "view")):
            return build_error("forbidden", "Journal viewing permission is required for this review.",
                               status_code=status.HTTP_403_FORBIDDEN)
        allocations = PaymentAllocation.objects.filter(payment_id=OuterRef("pk"))
        mismatch = allocations.exclude(invoice__enrolment__learner_id=OuterRef("learner_id"))
        invalid_invoice = allocations.filter(Q(invoice__deleted_at__isnull=False) | Q(invoice__status="cancelled"))
        payments = (Payment.all_objects.select_related("learner")
            .annotate(allocated_total=Coalesce(Sum("allocations__amount"), Value(Decimal("0")),
                                               output_field=DecimalField(max_digits=18, decimal_places=4)),
                      has_allocations=Exists(allocations), has_mismatch=Exists(mismatch),
                      has_invalid_invoice=Exists(invalid_invoice),
                      has_online=Exists(OnlinePaymentAttempt.objects.filter(payment_id=OuterRef("pk"))),
                      has_journal=Exists(JournalEntry.objects.filter(reference=OuterRef("number"))))
            .filter((Q(deleted_at__isnull=False) & (Q(has_allocations=True) | Q(has_online=True) | Q(has_journal=True)))
                    | Q(allocated_total__gt=F("amount")) | Q(has_mismatch=True) | Q(has_invalid_invoice=True))
            .order_by("-received_on", "-id"))
        search = request.query_params.get("search", "").strip()[:100]
        if search:
            payments = payments.filter(Q(number__icontains=search) | Q(learner__admission_no__icontains=search)
                                       | Q(learner__first_name__icontains=search) | Q(learner__last_name__icontains=search))
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(payments, request, view=self)
        rows = []
        for payment in page:
            reasons = []
            if payment.deleted_at and payment.has_allocations:
                reasons.append("deleted_with_allocations")
            if payment.deleted_at and payment.has_online:
                reasons.append("deleted_with_online_link")
            if payment.deleted_at and payment.has_journal:
                reasons.append("deleted_with_matching_journal_reference")
            if payment.allocated_total > payment.amount:
                reasons.append("receipt_overallocated")
            if payment.has_mismatch:
                reasons.append("allocation_learner_mismatch")
            if payment.has_invalid_invoice:
                reasons.append("allocation_to_cancelled_or_deleted_invoice")
            rows.append({"id": payment.pk, "number": payment.number, "learner": payment.learner.full_name,
                         "admission_no": payment.learner.admission_no, "received_on": payment.received_on,
                         "amount": payment.amount, "allocated_total": payment.allocated_total,
                         "deleted_at": payment.deleted_at, "reasons": reasons})
        return paginator.get_paginated_response(stringify_decimals(rows))


class AllocationHistoryRowSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    allocation_id = serializers.IntegerField()
    receipt = serializers.CharField()
    invoice = serializers.CharField()
    learner = serializers.CharField()
    admission_no = serializers.CharField()
    action = serializers.CharField()
    amount_before = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True)
    amount_after = serializers.DecimalField(max_digits=18, decimal_places=4, allow_null=True)
    revision_before = serializers.IntegerField(allow_null=True)
    revision_after = serializers.IntegerField(allow_null=True)
    reason = serializers.CharField(allow_blank=True)
    actor = serializers.CharField(allow_null=True)
    occurred_at = serializers.DateTimeField()


class AllocationHistoryPageSerializer(ReceiptExceptionPageSerializer):
    results = AllocationHistoryRowSerializer(many=True)


class AllocationHistoryView(APIView):
    """Read only events recorded by the allocation services after rollout."""

    permission_classes = [HasModulePermission]
    permission_module = "billing.report"

    @extend_schema(summary="Read-only allocation change history",
                   parameters=[OpenApiParameter("search", str), OpenApiParameter("page", int),
                               OpenApiParameter("page_size", int)],
                   responses={200: AllocationHistoryPageSerializer})
    def get(self, request):
        events = PaymentAllocationEvent.objects.select_related("payment__learner", "invoice", "actor")
        search = request.query_params.get("search", "").strip()[:100]
        if search:
            events = events.filter(Q(payment__number__icontains=search) | Q(invoice__number__icontains=search)
                                   | Q(payment__learner__admission_no__icontains=search)
                                   | Q(payment__learner__first_name__icontains=search)
                                   | Q(payment__learner__last_name__icontains=search))
        paginator = DefaultPagination()
        page = paginator.paginate_queryset(events, request, view=self)
        rows = [{"id": event.pk, "allocation_id": event.allocation_id_snapshot,
                 "receipt": event.payment.number, "invoice": event.invoice.number,
                 "learner": event.payment.learner.full_name, "admission_no": event.payment.learner.admission_no,
                 "action": event.action, "amount_before": event.amount_before, "amount_after": event.amount_after,
                 "revision_before": event.revision_before, "revision_after": event.revision_after,
                 "reason": event.reason, "actor": event.actor_username_snapshot or None,
                 "occurred_at": event.occurred_at} for event in page]
        return paginator.get_paginated_response(stringify_decimals(rows))
