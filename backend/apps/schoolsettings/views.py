from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission

from .models import (
    AcademicTerm,
    AcademicYear,
    Currency,
    GradeBand,
    GradeScale,
    NumberSequence,
    School,
)
from .serializers import (
    AcademicTermSerializer,
    AcademicYearSerializer,
    CurrencySerializer,
    GradeBandSerializer,
    GradeScaleSerializer,
    NumberSequenceSerializer,
    SchoolSerializer,
)


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class SchoolView(APIView):
    """Singleton school profile."""

    permission_classes = [HasModulePermission]
    permission_module = "administration.school"

    @extend_schema(summary="Get school profile", responses={200: SchoolSerializer})
    def get(self, request):
        return Response(SchoolSerializer(School.load()).data)

    @extend_schema(
        summary="Update school profile",
        request=SchoolSerializer,
        responses={200: SchoolSerializer},
    )
    def patch(self, request):
        serializer = SchoolSerializer(School.load(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)


class CurrencyViewSet(AuditedViewSet):
    """
    The single currency master.

    MKS spread this across three overlapping tables — `currency` (4 rows),
    `currency_table` (foreign only) and `home_currency` (1 row) — with no key
    relating them, and `Homecurrencies_model::add()` wrote home-currency edits
    into `currency_table`, so editing the home currency silently did nothing.
    """

    queryset = Currency.objects.all()
    serializer_class = CurrencySerializer
    permission_module = "administration.currency"
    search_fields = ("code", "name")
    filterset_fields = ("is_active", "is_base")
    permission_action_map = {"set_base": "change", "base": "view"}

    def perform_create(self, serializer):
        serializer.save()

    def perform_update(self, serializer):
        serializer.save()

    @extend_schema(request=None, responses=CurrencySerializer)
    @action(detail=True, methods=["post"], url_path="set-base")
    def set_base(self, request, pk=None):
        """Move the base currency. Refused once any exchange rate exists."""
        from apps.currency.services import currency_service

        currency = self.get_object()
        try:
            currency_service.set_base_currency(currency=currency, user=request.user)
        except currency_service.CurrencyError as exc:
            return build_error(
                "base_currency_change_blocked",
                str(exc),
                status_code=status.HTTP_409_CONFLICT,
            )
        return Response(CurrencySerializer(currency).data)

    @extend_schema(responses=CurrencySerializer)
    @action(detail=False, methods=["get"])
    def base(self, request):
        """The current base currency, or 404 if the school has not set one."""
        from apps.currency.services import currency_service

        try:
            base = currency_service.get_base_currency()
        except currency_service.NoBaseCurrency as exc:
            return build_error(
                "no_base_currency", str(exc), status_code=status.HTTP_404_NOT_FOUND
            )
        return Response(CurrencySerializer(base).data)


class AcademicYearViewSet(AuditedViewSet):
    queryset = AcademicYear.objects.prefetch_related("terms").all()
    serializer_class = AcademicYearSerializer
    permission_module = "administration.academic_year"
    search_fields = ("name",)
    permission_action_map = {"set_current": "change"}

    @extend_schema(summary="Make this the current academic year", request=None)
    @action(detail=True, methods=["post"], url_path="set-current")
    def set_current(self, request, pk=None):
        year = self.get_object()
        with transaction.atomic():
            AcademicYear.objects.filter(is_current=True).update(is_current=False)
            year.is_current = True
            year.updated_by = request.user
            year.save(update_fields=["is_current", "updated_by", "updated_at"])
        return Response(self.get_serializer(year).data)


class AcademicTermViewSet(AuditedViewSet):
    queryset = AcademicTerm.objects.select_related("year").all()
    serializer_class = AcademicTermSerializer
    permission_module = "administration.academic_term"
    filterset_fields = ("year", "is_current")
    search_fields = ("name",)
    permission_action_map = {"set_current": "change"}

    @extend_schema(summary="Make this the current term", request=None)
    @action(detail=True, methods=["post"], url_path="set-current")
    def set_current(self, request, pk=None):
        term = self.get_object()
        with transaction.atomic():
            AcademicTerm.objects.filter(is_current=True).update(is_current=False)
            term.is_current = True
            term.updated_by = request.user
            term.save(update_fields=["is_current", "updated_by", "updated_at"])
        return Response(self.get_serializer(term).data)


class GradeScaleViewSet(AuditedViewSet):
    queryset = GradeScale.objects.prefetch_related("bands").all()
    serializer_class = GradeScaleSerializer
    permission_module = "administration.grade_scale"
    search_fields = ("name",)


class GradeBandViewSet(AuditedViewSet):
    queryset = GradeBand.objects.select_related("scale").all()
    serializer_class = GradeBandSerializer
    permission_module = "administration.grade_scale"
    filterset_fields = ("scale",)

    def perform_create(self, serializer):
        serializer.save()

    def perform_update(self, serializer):
        serializer.save()


class NumberSequenceViewSet(
    viewsets.mixins.ListModelMixin,
    viewsets.mixins.RetrieveModelMixin,
    viewsets.mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """
    Sequences are configurable but never created or deleted through the API —
    modules declare the sequences they need.
    """

    queryset = NumberSequence.objects.all()
    serializer_class = NumberSequenceSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.numbering"

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class CurrentContextView(APIView):
    """
    The academic context nearly every screen needs.

    BR-SYS-001: in MKS the academic session was an implicit global read from
    session state, which made it easy to write records into the wrong year. Here
    it is served explicitly and passed as a real parameter.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Current academic year and term", responses={200: dict})
    def get(self, request):
        year = AcademicYear.objects.filter(is_current=True).first()
        term = AcademicTerm.objects.select_related("year").filter(is_current=True).first()
        return Response(
            {
                "school_name": School.load().name,
                "academic_year": AcademicYearSerializer(year).data if year else None,
                "academic_term": AcademicTermSerializer(term).data if term else None,
            },
            status=status.HTTP_200_OK,
        )
