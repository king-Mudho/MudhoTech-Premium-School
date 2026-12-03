import csv

from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import ClassSection
from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicTerm, AcademicYear

from .models import (
    Discount,
    FeeCategory,
    FeeStructure,
    FeeStructureLine,
    FeeType,
    Invoice,
    Payment,
    PaymentAllocation,
)
from .serializers import (
    AllocationEntrySerializer,
    ApplyDiscountSerializer,
    DiscountSerializer,
    FeeCategorySerializer,
    FeeStructureLineSerializer,
    FeeStructureSerializer,
    FeeTypeSerializer,
    InvoiceSerializer,
    PaymentAllocationSerializer,
    PaymentSerializer,
    RaiseInvoicesSerializer,
    RaiseLearnerInvoiceSerializer,
    ReceivePaymentSerializer,
    ReverseAllocationSerializer,
)
from .services import invoicing_service, payment_service


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


# ------------------------------------------------------------- fee structure


class FeeCategoryViewSet(AuditedViewSet):
    queryset = FeeCategory.objects.all()
    serializer_class = FeeCategorySerializer
    permission_module = "billing.fee_structure"
    search_fields = ("name",)


class FeeTypeViewSet(AuditedViewSet):
    queryset = FeeType.objects.select_related("category")
    serializer_class = FeeTypeSerializer
    permission_module = "billing.fee_structure"
    search_fields = ("name", "code")
    filterset_fields = ("category", "is_active")


class FeeStructureViewSet(AuditedViewSet):
    queryset = FeeStructure.objects.select_related(
        "academic_year", "term", "class_level"
    ).prefetch_related("lines__fee_type")
    serializer_class = FeeStructureSerializer
    permission_module = "billing.fee_structure"
    filterset_fields = ("academic_year", "term", "class_level", "is_active")
    search_fields = ("name",)


class FeeStructureLineViewSet(AuditedViewSet):
    queryset = FeeStructureLine.objects.select_related("structure", "fee_type")
    serializer_class = FeeStructureLineSerializer
    permission_module = "billing.fee_structure"
    filterset_fields = ("structure", "fee_type")


class DiscountViewSet(AuditedViewSet):
    queryset = Discount.objects.select_related("academic_year")
    serializer_class = DiscountSerializer
    permission_module = "billing.discount"
    filterset_fields = ("academic_year", "kind", "is_active")
    search_fields = ("name", "code")


# ------------------------------------------------------------------ invoices


class InvoiceViewSet(AuditedViewSet):
    queryset = Invoice.objects.select_related(
        "enrolment__learner",
        "enrolment__class_section__class_level",
        "enrolment__class_section__section",
        "term",
        "academic_year",
        "structure",
    ).prefetch_related("lines__fee_type", "discounts__discount", "allocations")
    serializer_class = InvoiceSerializer
    permission_module = "billing.invoice"
    filterset_fields = ("enrolment", "academic_year", "term", "status", "structure")
    search_fields = (
        "number",
        "enrolment__learner__first_name",
        "enrolment__learner__last_name",
        "enrolment__learner__admission_no",
    )
    ordering_fields = ("issued_on", "number")
    permission_action_map = {
        "raise_for_class": "add",
        "raise_for_learner": "add",
        "apply_discount": "approve",
        "cancel": "approve",
    }
    permission_module_map = {"apply_discount": "billing.discount"}

    @extend_schema(summary="Raise one learner invoice from a fee structure", request=RaiseLearnerInvoiceSerializer, responses={201: InvoiceSerializer})
    @action(detail=False, methods=["post"], url_path="raise-for-learner")
    def raise_for_learner(self, request):
        serializer = RaiseLearnerInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                enrolment = Enrolment.objects.select_for_update().select_related("learner", "academic_year", "class_section__class_level").filter(pk=data["enrolment"], is_active=True, learner__is_active=True).first()
                structure = FeeStructure.objects.select_related("term", "class_level").filter(pk=data["structure"], is_active=True).first()
                if not enrolment or not structure:
                    return build_error("not_found", "An active enrolment and fee structure are required.", status_code=404)
                if structure.academic_year_id != enrolment.academic_year_id or structure.term.year_id != structure.academic_year_id:
                    return build_error("term_year_mismatch", "The fee structure must belong to the enrolment's academic year and term.", status_code=409)
                invoice = invoicing_service.raise_invoice(enrolment=enrolment, structure=structure, due_on=data.get("due_on"), user=request.user)
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=409)
        except IntegrityError:
            return build_error("invoice_exists", "An invoice for this learner and fee structure already exists.", status_code=409)
        return Response(self.get_serializer(invoice).data, status=201)

    @extend_schema(
        summary="Raise invoices for a whole class from a fee structure",
        request=RaiseInvoicesSerializer,
        responses={200: dict},
    )
    @action(detail=False, methods=["post"], url_path="raise-for-class")
    def raise_for_class(self, request):
        serializer = RaiseInvoicesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        structure = FeeStructure.objects.filter(pk=data["structure"]).first()
        class_section = ClassSection.objects.filter(pk=data["class_section"]).first()
        if structure is None or class_section is None:
            return build_error(
                "not_found",
                "Fee structure or class-section not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        result = invoicing_service.raise_invoices_for_class(
            structure=structure,
            class_section=class_section,
            issued_on=data.get("issued_on"),
            due_on=data.get("due_on"),
            user=request.user,
        )
        return Response(result)

    @extend_schema(
        summary="Apply a discount to this invoice",
        request=ApplyDiscountSerializer,
        responses={200: InvoiceSerializer},
    )
    @action(detail=True, methods=["post"], url_path="apply-discount")
    def apply_discount(self, request, pk=None):
        invoice = self.get_object()
        serializer = ApplyDiscountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        discount = Discount.objects.filter(
            pk=serializer.validated_data["discount"], is_active=True
        ).first()
        if discount is None:
            return build_error(
                "not_found",
                "Discount not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            invoicing_service.apply_discount(
                invoice=invoice,
                discount=discount,
                note=serializer.validated_data.get("note", ""),
                user=request.user,
            )
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)

        invoice.refresh_from_db()
        return Response(self.get_serializer(invoice).data)

    @extend_schema(summary="Cancel an invoice", request=None, responses={200: InvoiceSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        invoice = self.get_object()
        try:
            invoicing_service.cancel_invoice(invoice=invoice, user=request.user)
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        invoice.refresh_from_db()
        return Response(self.get_serializer(invoice).data)


# ------------------------------------------------------------------ payments


class PaymentViewSet(AuditedViewSet):
    queryset = Payment.objects.select_related("learner", "received_by").prefetch_related(
        "allocations__invoice__term"
    )
    serializer_class = PaymentSerializer
    permission_module = "billing.payment"
    filterset_fields = ("learner", "method", "received_on")
    search_fields = (
        "number",
        "reference",
        "learner__first_name",
        "learner__last_name",
        "learner__admission_no",
    )
    ordering_fields = ("received_on", "number")
    permission_action_map = {"receipt": "view", "allocate": "change"}

    def update(self, request, *args, **kwargs):
        if any(key != "note" for key in request.data.keys()):
            return build_error("immutable_receipt", "Only the receipt note can be edited. Financial corrections require an audited workflow.")
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        # Avoid saving stale financial fields over a concurrent service update.
        with transaction.atomic():
            serializer.instance = Payment.objects.select_for_update().filter(pk=serializer.instance.pk).first()
            if serializer.instance is None:
                raise Http404
            serializer.save(updated_by=self.request.user)

    def create(self, request, *args, **kwargs):
        """
        BR-BIL-007. Legacy's `addstudentfee()` had NO permission check on the
        method that recorded money. This one is gated on `billing.payment.add`
        like any other write.
        """
        serializer = ReceivePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        learner = Learner.objects.filter(pk=data["learner"]).first()
        if learner is None:
            return build_error(
                "not_found", "Learner not found.", status_code=status.HTTP_404_NOT_FOUND
            )

        try:
            with transaction.atomic():
                payment = payment_service.receive_payment(
                    learner=learner,
                    amount=data["amount"],
                    method=data["method"],
                    received_on=data.get("received_on"),
                    reference=data.get("reference", ""),
                    note=data.get("note", ""),
                    allocations=data.get("allocations"),
                    tender_currency=data.get("tender_currency"),
                    user=request.user,
                )
                if data.get("auto_allocate"):
                    payment_service.auto_allocate(payment=payment, user=request.user)
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)

        payment.refresh_from_db()
        return Response(
            PaymentSerializer(payment).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(
        summary="Allocate part of this receipt to an invoice",
        request=AllocationEntrySerializer,
        responses={200: PaymentSerializer},
    )
    @action(detail=True, methods=["post"])
    def allocate(self, request, pk=None):
        payment = self.get_object()
        serializer = AllocationEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invoice_id = serializer.validated_data["invoice"]
        amount = serializer.validated_data["amount"]

        try:
            payment_service.allocate(
                payment=payment,
                invoice_id=invoice_id,
                amount=amount,
                user=request.user,
            )
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)

        payment.refresh_from_db()
        return Response(PaymentSerializer(payment).data)

    @extend_schema(summary="Receipt for printing", responses={200: dict})
    @action(detail=True, methods=["get"])
    def receipt(self, request, pk=None):
        payment = self.get_object()
        return Response(stringify_decimals(payment_service.receipt(payment)))

    def destroy(self, request, *args, **kwargs):
        """Soft-delete only receipts without dependent financial records."""
        payment = self.get_object()
        try:
            payment_service.delete_unlinked_payment(payment=payment, user=request.user)
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PaymentAllocationViewSet(AuditedViewSet):
    queryset = PaymentAllocation.objects.select_related("payment", "invoice__term")
    serializer_class = PaymentAllocationSerializer
    permission_module = "billing.payment"
    filterset_fields = ("payment", "invoice")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            allocation = payment_service.allocate(payment=serializer.validated_data["payment"],
                invoice_id=serializer.validated_data["invoice"].pk,
                amount=serializer.validated_data["amount"], user=request.user, merge_existing=False,
                reason=serializer.validated_data.get("reason", ""))
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(allocation).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        allocation = self.get_object()
        serializer = self.get_serializer(allocation, data=request.data, partial=kwargs.pop("partial", False))
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if (("payment" in data and data["payment"].pk != allocation.payment_id)
                or ("invoice" in data and data["invoice"].pk != allocation.invoice_id)):
            return build_error("allocation_reassignment", "Reverse this allocation before assigning it to another receipt or invoice.", status_code=409)
        try:
            updated = payment_service.change_allocation_amount(allocation=allocation,
                amount=data.get("amount", allocation.amount), user=request.user, reason=data.get("reason", ""),
                expected_revision=data.get("expected_revision"))
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(updated).data)

    def destroy(self, request, *args, **kwargs):
        """Reversing an allocation returns the money to the receipt as credit."""
        allocation = self.get_object()
        serializer = ReverseAllocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            payment_service.reverse_allocation(allocation=allocation, user=request.user,
                reason=serializer.validated_data["reason"], expected_revision=serializer.validated_data["expected_revision"])
        except invoicing_service.BillingError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------- reports


class LearnerStatementView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "billing.statement"

    @extend_schema(
        summary="Statement of account for one learner",
        parameters=[
            OpenApiParameter("learner", int, required=True),
            OpenApiParameter("academic_year", int),
            OpenApiParameter("term", int),
        ],
        responses={200: dict},
    )
    def get(self, request):
        learner = Learner.objects.filter(pk=request.query_params.get("learner")).first()
        if learner is None:
            return build_error(
                "missing_parameter", "A valid learner is required."
            )
        year = AcademicYear.objects.filter(
            pk=request.query_params.get("academic_year")
        ).first()
        term = AcademicTerm.objects.filter(pk=request.query_params.get("term")).first()

        statement = invoicing_service.learner_statement(
            learner=learner, academic_year=year, term=term
        )
        return Response(stringify_decimals(statement))


class OutstandingReportView(APIView):
    """
    The report legacy got wrong — it read the payment total from the wrong level
    of the JSON blob and always found nothing, so every learner appeared to owe
    the full fee.
    """

    permission_classes = [HasModulePermission]
    permission_module = "billing.report"

    @extend_schema(
        summary="Outstanding fees",
        parameters=[
            OpenApiParameter("term", int),
            OpenApiParameter("academic_year", int),
            OpenApiParameter("class_section", int),
            OpenApiParameter("export", str, description="Set to 'csv' to download"),
        ],
        responses={200: dict},
    )
    def get(self, request):
        term = AcademicTerm.objects.filter(pk=request.query_params.get("term")).first()
        year = AcademicYear.objects.filter(
            pk=request.query_params.get("academic_year")
        ).first()
        class_section = ClassSection.objects.filter(
            pk=request.query_params.get("class_section")
        ).first()

        rows = invoicing_service.outstanding_report(
            term=term, academic_year=year, class_section=class_section
        )

        if request.query_params.get("export") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="outstanding.csv"'
            writer = csv.writer(response)
            writer.writerow(
                ["Invoice", "Admission No", "Learner", "Class", "Term", "Total", "Paid", "Balance", "Due"]
            )
            for row in rows:
                writer.writerow(
                    [
                        row["number"],
                        row["admission_no"],
                        row["learner"],
                        row["class_section"],
                        row["term"],
                        row["total"],
                        row["paid"],
                        row["balance"],
                        row["due_on"] or "",
                    ]
                )
            return response

        return Response(stringify_decimals(rows))
