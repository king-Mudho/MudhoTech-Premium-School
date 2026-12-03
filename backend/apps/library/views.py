import csv

from django.db import transaction
from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.library.models import Book, LibraryMember, LibrarySettings, Loan
from apps.library.serializers import (
    BookSerializer,
    CatalogueRowSerializer,
    IssueBookSerializer,
    LibraryMemberSerializer,
    LibrarySettingsSerializer,
    LoanSerializer,
    OverdueRowSerializer,
    ReturnBookSerializer,
)
from apps.library.services import library_service
from apps.library.services.library_service import LibraryError


def _error(exc: LibraryError):
    return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)


def _date_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, build_error(
            "invalid_date",
            f"{name} must be YYYY-MM-DD.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


class BookViewSet(viewsets.ModelViewSet):
    queryset = Book.objects.select_related("subject")
    serializer_class = BookSerializer
    permission_classes = [HasModulePermission]
    permission_module = "library.book"
    search_fields = ("accession_no", "title", "author", "isbn")
    filterset_fields = ("subject", "is_active")
    ordering_fields = ("title", "accession_no")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    @transaction.atomic
    def perform_update(self, serializer):
        book = Book.objects.select_for_update().get(pk=serializer.instance.pk)
        copies = serializer.validated_data.get("total_copies")
        if copies is not None and copies < book.copies_on_loan:
            raise serializers.ValidationError({"total_copies": "The count cannot be less than the number of copies currently on loan."})
        serializer.instance = book
        serializer.save(updated_by=self.request.user)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        """A title with copies out is not removed — the loans reference it."""
        book = Book.objects.select_for_update().get(pk=self.get_object().pk)
        if book.loans.filter(returned_on__isnull=True).exists():
            return build_error(
                "book_on_loan",
                f"{book.title} has copies out. Take them back before removing it.",
                status_code=status.HTTP_409_CONFLICT,
            )
        book.delete(deleted_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LibraryMemberViewSet(viewsets.ModelViewSet):
    queryset = LibraryMember.objects.select_related("learner", "staff")
    serializer_class = LibraryMemberSerializer
    permission_classes = [HasModulePermission]
    permission_module = "library.member"
    search_fields = ("card_no", "learner__first_name", "learner__last_name", "staff__employee_id", "staff__user__first_name", "staff__user__last_name")
    filterset_fields = ("status",)
    permission_action_map = {"history": "view"}

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(responses=None)
    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        """
        Every loan this member has had, with how late each one was — the
        question legacy destroyed the due date to answer.
        """
        return Response(
            stringify_decimals(
                library_service.member_history(member=self.get_object())
            )
        )


class LoanViewSet(viewsets.ModelViewSet):
    queryset = Loan.objects.select_related(
        "book", "member__learner", "member__staff"
    )
    serializer_class = LoanSerializer
    permission_classes = [HasModulePermission]
    permission_module = "library.issue"
    search_fields = ("book__title", "book__accession_no", "member__card_no")
    filterset_fields = ("book", "member", "is_lost")
    ordering_fields = ("issued_on", "due_on")
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {
        "return_book": "change",
        "renew": "change",
        "lost": "approve",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        outstanding = self.request.query_params.get("outstanding")
        if outstanding == "true":
            queryset = queryset.filter(returned_on__isnull=True)
        elif outstanding == "false":
            queryset = queryset.filter(returned_on__isnull=False)
        return queryset

    def create(self, request, *args, **kwargs):
        """Issue a copy."""
        serializer = IssueBookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        book = Book.objects.filter(pk=data["book"]).first()
        member = LibraryMember.objects.filter(pk=data["member"]).first()
        if book is None or member is None:
            return build_error(
                "not_found",
                "That book or member does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            loan = library_service.issue_book(
                book=book,
                member=member,
                issued_on=data.get("issued_on"),
                due_on=data.get("due_on"),
                user=request.user,
            )
        except LibraryError as exc:
            return _error(exc)
        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReturnBookSerializer, responses=LoanSerializer)
    @action(detail=True, methods=["post"], url_path="return")
    def return_book(self, request, pk=None):
        """
        Take a book back. `returned_on` is written to its own field; `due_on`
        is untouched — legacy overwrote it, destroying the record of lateness.
        """
        serializer = ReturnBookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            loan = library_service.return_book(
                loan=self.get_object(),
                returned_on=data.get("returned_on"),
                waive_fine=data["waive_fine"],
                note=data.get("note", ""),
                user=request.user,
            )
        except LibraryError as exc:
            return _error(exc)
        return Response(LoanSerializer(loan).data)

    @extend_schema(request=None, responses=LoanSerializer)
    @action(detail=True, methods=["post"])
    def renew(self, request, pk=None):
        try:
            loan = library_service.renew_loan(loan=self.get_object(), user=request.user)
        except LibraryError as exc:
            return _error(exc)
        return Response(LoanSerializer(loan).data)

    @extend_schema(request=None, responses=LoanSerializer)
    @action(detail=True, methods=["post"])
    def lost(self, request, pk=None):
        """Write a copy off at cost, closing the loan."""
        try:
            loan = library_service.mark_lost(loan=self.get_object(), user=request.user)
        except LibraryError as exc:
            return _error(exc)
        return Response(LoanSerializer(loan).data)


class OverdueView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "library.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str), OpenApiParameter("export", str)],
        responses=OverdueRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        result = library_service.overdue_report(as_of=as_of)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "library-overdue.csv",
                ["Accession", "Book", "Card", "Member", "Issued", "Due",
                 "Days overdue", "Fine"],
                [
                    [r["accession_no"], r["book"], r["card_no"], r["member"],
                     r["issued_on"], r["due_on"], r["days_overdue"], r["fine"]]
                    for r in result["rows"]
                ]
                + [["", "", "", "TOTAL", "", "", "", result["total_fine"]]],
            )
        return Response(stringify_decimals(result))


class CatalogueView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "library.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("subject", int),
            OpenApiParameter("available", str, description="Pass `true` to hide titles all out."),
            OpenApiParameter("export", str),
        ],
        responses=CatalogueRowSerializer(many=True),
    )
    def get(self, request):
        from apps.academics.models import Subject

        subject = Subject.objects.filter(
            pk=request.query_params.get("subject")
        ).first()
        result = library_service.catalogue_report(
            subject=subject,
            only_available=request.query_params.get("available") == "true",
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "library-catalogue.csv",
                ["Accession", "Title", "Author", "Subject", "Rack", "Copies",
                 "On loan", "Available"],
                [
                    [r["accession_no"], r["title"], r["author"], r["subject"] or "",
                     r["rack"], r["total_copies"], r["on_loan"], r["available"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class LibrarySettingsView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "library.book"
    permission_action_map = {"get": "view", "patch": "change"}

    @extend_schema(responses=LibrarySettingsSerializer)
    def get(self, request):
        return Response(LibrarySettingsSerializer(LibrarySettings.load()).data)

    @extend_schema(
        request=LibrarySettingsSerializer, responses=LibrarySettingsSerializer
    )
    def patch(self, request):
        serializer = LibrarySettingsSerializer(
            LibrarySettings.load(), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
