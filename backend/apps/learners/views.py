import csv

from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied

from apps.academics.models import ClassSection
from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.schoolsettings.models import AcademicYear

from .models import (
    Enrolment,
    Guardian,
    House,
    Learner,
    LearnerCategory,
    LearnerDocument,
    LearnerGuardian,
)
from .serializers import (
    EnrolmentSerializer,
    GuardianSerializer,
    HouseSerializer,
    LearnerCategorySerializer,
    LearnerCreateSerializer,
    LearnerDetailSerializer,
    LearnerDocumentSerializer,
    LearnerGuardianSerializer,
    LearnerListSerializer,
    PromotionSerializer,
    PortalLoginSerializer,
)
from .services import admission_service, enrolment_service


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


def _create_portal_login(request, person):
    if not request.user.has_module_action("administration.user", "approve"):
        raise PermissionDenied("User administration approval is required to create a portal login.")
    serializer = PortalLoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        account = admission_service.provision_portal_login(person=person, password=serializer.validated_data["temporary_password"], actor=request.user, request=request)
    except admission_service.AdmissionError as exc:
        return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
    return Response({"username": account.username, "must_change_password": True}, status=status.HTTP_201_CREATED)


class LearnerCategoryViewSet(AuditedViewSet):
    queryset = LearnerCategory.objects.all()
    serializer_class = LearnerCategorySerializer
    permission_module = "learners.category"
    search_fields = ("name",)
    filterset_fields = ("is_active",)


class HouseViewSet(AuditedViewSet):
    queryset = House.objects.all()
    serializer_class = HouseSerializer
    permission_module = "learners.category"
    search_fields = ("name",)
    filterset_fields = ("is_active",)


class GuardianViewSet(AuditedViewSet):
    queryset = Guardian.objects.select_related("user").all()
    serializer_class = GuardianSerializer
    permission_module = "learners.guardian"
    search_fields = ("first_name", "last_name", "phone", "email")
    filterset_fields = ("is_active",)
    ordering_fields = ("last_name", "created_at")
    permission_action_map = {"portal_login": "change"}

    @extend_schema(summary="Create a guardian portal login", request=PortalLoginSerializer, responses={201: dict})
    @action(detail=True, methods=["post"], url_path="portal-login")
    def portal_login(self, request, pk=None):
        return _create_portal_login(request, self.get_object())

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if str(request.data.get("create_login", "")).lower() == "true" and not request.user.has_module_action("administration.user", "approve"):
            raise PermissionDenied("User administration approval is required to create a portal login.")
        guardian = admission_service.create_guardian(
            create_login=str(request.data.get("create_login", "")).lower() == "true",
            user=request.user,
            **serializer.validated_data,
        )
        return Response(
            self.get_serializer(guardian).data, status=status.HTTP_201_CREATED
        )


class LearnerViewSet(AuditedViewSet):
    permission_module = "learners.learner"
    search_fields = ("admission_no", "first_name", "last_name", "phone", "email")
    filterset_fields = ("is_active", "gender", "category", "house")
    ordering_fields = ("last_name", "admission_no", "admitted_on")
    permission_action_map = {"portal_login": "change", "add_guardian": "add"}
    permission_module_map = {"add_guardian": "learners.guardian"}

    @extend_schema(summary="Create a learner portal login", request=PortalLoginSerializer, responses={201: dict})
    @action(detail=True, methods=["post"], url_path="portal-login")
    def portal_login(self, request, pk=None):
        return _create_portal_login(request, self.get_object())

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Learner.objects.none()
        queryset = Learner.objects.select_related("category", "house", "user")

        # Filter by current placement without an N+1 per row.
        year_id = self.request.query_params.get("academic_year")
        class_section_id = self.request.query_params.get("class_section")
        if class_section_id:
            queryset = queryset.filter(
                enrolments__class_section_id=class_section_id,
                **({"enrolments__academic_year_id": year_id} if year_id else {}),
            ).distinct()
        elif year_id:
            queryset = queryset.filter(enrolments__academic_year_id=year_id).distinct()

        # Attach the learner's placement for the year being viewed (the current
        # one unless a year filter is given), so the list serializer can show a
        # class without an N+1. Without this the "Class" column was always blank.
        placement_year_id = year_id or (
            AcademicYear.objects.filter(is_current=True)
            .values_list("id", flat=True)
            .first()
        )
        if placement_year_id:
            queryset = queryset.prefetch_related(
                Prefetch(
                    "enrolments",
                    queryset=Enrolment.objects.filter(
                        academic_year_id=placement_year_id, is_active=True
                    ).select_related(
                        "class_section__class_level", "class_section__section"
                    ),
                    to_attr="_current_enrolments",
                )
            )

        return queryset

    def get_serializer_class(self):
        if self.action == "create":
            return LearnerCreateSerializer
        if self.action in ("list",):
            return LearnerListSerializer
        return LearnerDetailSerializer

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        return response

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        create_login = data.pop("create_login", True)
        if create_login and not request.user.has_module_action("administration.user", "approve"):
            raise PermissionDenied("User administration approval is required to create a portal login.")
        admission_no = data.pop("admission_no", "") or None

        try:
            learner = admission_service.admit_learner(
                admission_no=admission_no,
                create_login=create_login,
                user=request.user,
                **data,
            )
        except admission_service.AdmissionError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)

        return Response(
            LearnerDetailSerializer(learner).data, status=status.HTTP_201_CREATED
        )

    def destroy(self, request, *args, **kwargs):
        """Learners are withdrawn, never destroyed — academic and financial history depends on them."""
        learner = self.get_object()
        # BR-LRN-018. A deleted learner must not keep a working portal login.
        with transaction.atomic():
            if learner.is_active or (learner.user_id and learner.user.is_active):
                admission_service.set_learner_active(
                    learner=learner, is_active=False, user=request.user
                )
            learner.delete(deleted_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(summary="Activate or withdraw a learner", request=None)
    @action(detail=True, methods=["post"], url_path="set-active")
    def set_active(self, request, pk=None):
        learner = self.get_object()
        is_active = bool(request.data.get("is_active", True))
        admission_service.set_learner_active(
            learner=learner, is_active=is_active, user=request.user
        )
        return Response(LearnerDetailSerializer(learner).data)

    @extend_schema(summary="Link a guardian to this learner")
    @action(detail=True, methods=["post"], url_path="guardians")
    def add_guardian(self, request, pk=None):
        learner = self.get_object()
        guardian_id = request.data.get("guardian")
        if not guardian_id:
            return build_error("missing_parameter", "A guardian is required.")
        try:
            link = admission_service.link_guardian(
                learner=learner,
                guardian=Guardian.objects.get(pk=guardian_id),
                relationship=request.data.get("relationship", "guardian"),
                is_primary=bool(request.data.get("is_primary", False)),
                user=request.user,
            )
        except Guardian.DoesNotExist:
            return build_error(
                "not_found", "That guardian does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        except admission_service.AdmissionError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(
            LearnerGuardianSerializer(link).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(summary="Siblings — learners sharing a guardian")
    @action(detail=True, methods=["get"])
    def siblings(self, request, pk=None):
        learner = self.get_object()
        return Response(LearnerListSerializer(learner.siblings(), many=True).data)

    @extend_schema(
        summary="Export learners as CSV",
        parameters=[OpenApiParameter("academic_year", int), OpenApiParameter("class_section", int)],
        responses={200: bytes},
    )
    @action(detail=False, methods=["get"], url_path="export", url_name="export")
    def export_csv(self, request):
        """Legacy offered a CSV export of students (Student.php via csv_helper)."""
        queryset = self.filter_queryset(self.get_queryset())

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="learners.csv"'
        writer = csv.writer(response)
        writer.writerow(
            [
                "Admission No",
                "First Name",
                "Last Name",
                "Gender",
                "Date of Birth",
                "Category",
                "House",
                "Phone",
                "Email",
                "Active",
            ]
        )
        for learner in queryset.iterator(chunk_size=500):
            writer.writerow(
                [
                    learner.admission_no,
                    learner.first_name,
                    learner.last_name,
                    learner.get_gender_display(),
                    learner.date_of_birth or "",
                    learner.category.name if learner.category else "",
                    learner.house.name if learner.house else "",
                    learner.phone,
                    learner.email,
                    "Yes" if learner.is_active else "No",
                ]
            )
        return response


class LearnerGuardianViewSet(AuditedViewSet):
    queryset = LearnerGuardian.objects.select_related("learner", "guardian")
    serializer_class = LearnerGuardianSerializer
    permission_module = "learners.guardian"
    filterset_fields = ("learner", "guardian", "is_primary")


class EnrolmentViewSet(AuditedViewSet):
    queryset = Enrolment.objects.select_related(
        "learner", "academic_year", "class_section__class_level", "class_section__section"
    )
    serializer_class = EnrolmentSerializer
    permission_module = "learners.enrolment"
    filterset_fields = ("academic_year", "class_section", "learner", "is_active")
    search_fields = ("learner__first_name", "learner__last_name", "learner__admission_no", "roll_no")

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            enrolment = enrolment_service.enrol(
                learner=serializer.validated_data["learner"],
                academic_year=serializer.validated_data["academic_year"],
                class_section=serializer.validated_data["class_section"],
                roll_no=serializer.validated_data.get("roll_no", ""),
                user=request.user,
            )
        except enrolment_service.EnrolmentError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        except IntegrityError:
            # Backstop for the roll-no uniqueness constraint.
            return build_error(
                "enrolment_conflict",
                "That roll number is already used in this class for this year.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return Response(
            self.get_serializer(enrolment).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(summary="Move a learner to another class in the same year")
    @action(detail=True, methods=["post"])
    def transfer(self, request, pk=None):
        enrolment = self.get_object()
        class_section_id = request.data.get("class_section")
        if not class_section_id:
            return build_error("missing_parameter", "A class_section is required.")

        try:
            class_section = ClassSection.objects.get(pk=class_section_id)
        except ClassSection.DoesNotExist:
            return build_error(
                "not_found",
                "That class-section does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            enrolment_service.transfer(
                enrolment=enrolment,
                class_section=class_section,
                roll_no=request.data.get("roll_no"),
                user=request.user,
            )
        except enrolment_service.EnrolmentError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        enrolment.refresh_from_db()
        return Response(self.get_serializer(enrolment).data)


class PromotionView(APIView):
    """
    BR-LRN-013. Legacy promoted by UPDATING `student_session` in place, which
    destroyed the previous year's class placement. Here it only inserts.
    """

    permission_classes = [HasModulePermission]
    permission_module = "academics.promotion"
    #: Promotion is an approval-grade action, not an ordinary POST/"add".
    #: An APIView has no DRF `action`, so the map is keyed on None.
    permission_action_map = {None: "approve"}

    @extend_schema(
        summary="Promote learners into the next academic year",
        request=PromotionSerializer,
        responses={200: dict},
    )
    def post(self, request):
        serializer = PromotionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            from_year = AcademicYear.objects.get(pk=data["from_year"])
            to_year = AcademicYear.objects.get(pk=data["to_year"])
        except AcademicYear.DoesNotExist:
            return build_error(
                "not_found", "Academic year not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            result = enrolment_service.promote(
                from_year=from_year,
                to_year=to_year,
                mapping=data["mapping"],
                learner_ids=data.get("learner_ids"),
                user=request.user,
            )
        except enrolment_service.EnrolmentError as exc:
            return build_error(exc.code, exc.message)
        return Response(result)


class LearnerDocumentViewSet(AuditedViewSet):
    queryset = LearnerDocument.objects.select_related("learner")
    serializer_class = LearnerDocumentSerializer
    permission_module = "learners.document"
    filterset_fields = ("learner",)


class ClassRegisterView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "learners.enrolment"

    @extend_schema(
        summary="Class register for a year",
        parameters=[
            OpenApiParameter("academic_year", int, required=True),
            OpenApiParameter("class_section", int, required=True),
        ],
        responses={200: EnrolmentSerializer(many=True)},
    )
    def get(self, request):
        year_id = request.query_params.get("academic_year")
        class_section_id = request.query_params.get("class_section")
        if not year_id or not class_section_id:
            return build_error(
                "missing_parameter",
                "Both academic_year and class_section are required.",
            )
        rows = (
            Enrolment.objects.filter(
                academic_year_id=year_id,
                class_section_id=class_section_id,
                is_active=True,
            )
            .select_related("learner", "class_section__class_level", "class_section__section", "academic_year")
            .order_by("roll_no", "learner__last_name")
        )
        return Response(EnrolmentSerializer(rows, many=True).data)


class LearnerSummaryView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "learners.learner"

    @extend_schema(summary="Learner counts", responses={200: dict})
    def get(self, request):
        return Response(
            {
                "total": Learner.objects.count(),
                "active": Learner.objects.filter(is_active=True).count(),
                "inactive": Learner.objects.filter(is_active=False).count(),
                "guardians": Guardian.objects.count(),
                "enrolments": Enrolment.objects.count(),
            }
        )
