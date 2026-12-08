import io

from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission

from .services import settings_service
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
    #: BR-SYS-002. A service function that refuses to remove a record in use.
    delete_with = None

    def destroy(self, request, *args, **kwargs):
        if self.delete_with is None:
            return super().destroy(request, *args, **kwargs)
        try:
            self.delete_with(self.get_object())
        except settings_service.SettingInUse as exc:
            return build_error(
                exc.code, exc.message, status_code=status.HTTP_409_CONFLICT
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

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


class SchoolLogoView(APIView):
    """
    Upload (POST, multipart `file`) or remove (DELETE) the school logo.

    The upload is checked and re-encoded as PNG (`certificates.branding`), so
    only plain pixels are kept. It prints on certificates and reports.
    """

    permission_classes = [HasModulePermission]
    permission_module = "administration.school"
    # The school record is never deleted; removing its logo is an edit to it.
    permission_action_map = {"post": "change", "delete": "change"}

    def get(self, request):
        """The current logo as a PNG data URI, for the settings page to show."""
        from PIL import Image

        from apps.certificates.branding import png_data_uri

        school = School.load()
        if not school.logo:
            return Response({"logo": None, "width_px": None, "height_px": None})
        with school.logo.open("rb") as fh:
            data = fh.read()
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
        return Response({"logo": png_data_uri(data), "width_px": width, "height_px": height})

    def post(self, request):
        from django.core.files.base import ContentFile

        from apps.certificates.branding import ImageRejected, clean_image
        from apps.core.exceptions import build_error

        upload = request.FILES.get("file")
        if upload is None:
            return build_error("file_required", "Choose an image to upload.")
        try:
            image = clean_image(upload, kind="logo")
        except ImageRejected as exc:
            return build_error(exc.code, exc.message)
        school = School.load()
        old = school.logo.name if school.logo else ""
        school.logo.save("school-logo.png", ContentFile(image.png), save=False)
        school.updated_by = request.user
        school.save()
        if old and old != school.logo.name:
            school.logo.storage.delete(old)
        return Response({**SchoolSerializer(school).data, "logo_width_px": image.width,
                         "logo_height_px": image.height})

    def delete(self, request):
        school = School.load()
        if school.logo:
            school.logo.delete(save=False)
            school.logo = None
            school.updated_by = request.user
            school.save()
        return Response(SchoolSerializer(school).data)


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
    delete_with = staticmethod(settings_service.delete_currency)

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
    delete_with = staticmethod(settings_service.delete_academic_year)

    @extend_schema(summary="Make this the current academic year", request=None)
    @action(detail=True, methods=["post"], url_path="set-current")
    def set_current(self, request, pk=None):
        year = settings_service.set_current_year(self.get_object(), user=request.user)
        return Response(self.get_serializer(year).data)


class AcademicTermViewSet(AuditedViewSet):
    queryset = AcademicTerm.objects.select_related("year").all()
    serializer_class = AcademicTermSerializer
    permission_module = "administration.academic_term"
    filterset_fields = ("year", "is_current")
    search_fields = ("name",)
    permission_action_map = {"set_current": "change"}
    delete_with = staticmethod(settings_service.delete_academic_term)

    @extend_schema(summary="Make this the current term (and its year)", request=None)
    @action(detail=True, methods=["post"], url_path="set-current")
    def set_current(self, request, pk=None):
        term = settings_service.set_current_term(self.get_object(), user=request.user)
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
