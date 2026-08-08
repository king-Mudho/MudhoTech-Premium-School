from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission

from .models import Department, Designation, StaffDocument, StaffProfile
from .serializers import (
    AssignRolesSerializer,
    DepartmentSerializer,
    DesignationSerializer,
    StaffCreateSerializer,
    StaffDetailSerializer,
    StaffDocumentSerializer,
    StaffListSerializer,
)
from .services import staff_service


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class DepartmentViewSet(AuditedViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_module = "staff.department"
    search_fields = ("name",)
    filterset_fields = ("is_active",)

    def destroy(self, request, *args, **kwargs):
        if self.get_object().staff.exists():
            return build_error(
                "department_in_use",
                "Staff are assigned to this department.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class DesignationViewSet(AuditedViewSet):
    queryset = Designation.objects.all()
    serializer_class = DesignationSerializer
    permission_module = "staff.designation"
    search_fields = ("name",)
    filterset_fields = ("is_active",)

    def destroy(self, request, *args, **kwargs):
        if self.get_object().staff.exists():
            return build_error(
                "designation_in_use",
                "Staff hold this designation.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class StaffViewSet(AuditedViewSet):
    queryset = StaffProfile.objects.select_related(
        "user", "department", "designation"
    ).prefetch_related("user__roles")
    permission_module = "staff.profile"
    search_fields = (
        "employee_id",
        "user__first_name",
        "user__last_name",
        "user__email",
        "contact_no",
    )
    filterset_fields = ("is_active", "department", "designation", "contract_type")
    ordering_fields = ("employee_id", "joined_on", "user__last_name")

    def get_serializer_class(self):
        if self.action == "create":
            return StaffCreateSerializer
        if self.action == "list":
            return StaffListSerializer
        return StaffDetailSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)

        try:
            staff = staff_service.onboard_staff(
                first_name=data.pop("first_name"),
                last_name=data.pop("last_name"),
                email=data.pop("email", None) or None,
                employee_id=data.pop("employee_id", "") or None,
                username=data.pop("username", "") or None,
                role_codes=data.pop("role_codes", []),
                user=request.user,
                **{k: v for k, v in data.items() if v not in (None, "")},
            )
        except staff_service.StaffError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)

        return Response(
            StaffDetailSerializer(staff).data, status=status.HTTP_201_CREATED
        )

    def destroy(self, request, *args, **kwargs):
        """Staff are marked as left, never destroyed — payroll and allocations reference them."""
        staff = self.get_object()
        staff.delete(deleted_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(summary="Activate or deactivate a staff member", request=None)
    @action(detail=True, methods=["post"], url_path="set-active")
    def set_active(self, request, pk=None):
        staff = self.get_object()
        staff_service.set_staff_active(
            staff=staff,
            is_active=bool(request.data.get("is_active", True)),
            left_on=request.data.get("left_on") or None,
            user=request.user,
        )
        return Response(StaffDetailSerializer(staff).data)

    @extend_schema(
        summary="Set this staff member's roles",
        request=AssignRolesSerializer,
        responses={200: StaffDetailSerializer},
    )
    @action(detail=True, methods=["post"], url_path="roles")
    def set_roles(self, request, pk=None):
        staff = self.get_object()
        serializer = AssignRolesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            staff_service.assign_roles(
                user_account=staff.user,
                role_codes=serializer.validated_data["role_codes"],
            )
        except staff_service.StaffError as exc:
            return build_error(exc.code, exc.message)
        staff.refresh_from_db()
        return Response(StaffDetailSerializer(staff).data)


class StaffDocumentViewSet(AuditedViewSet):
    queryset = StaffDocument.objects.select_related("staff")
    serializer_class = StaffDocumentSerializer
    permission_module = "staff.profile"
    filterset_fields = ("staff", "document_type")


class StaffSummaryView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "staff.profile"

    @extend_schema(summary="Staff counts", responses={200: dict})
    def get(self, request):
        return Response(
            {
                "total": StaffProfile.objects.count(),
                "active": StaffProfile.objects.filter(is_active=True).count(),
                "inactive": StaffProfile.objects.filter(is_active=False).count(),
                "departments": Department.objects.filter(is_active=True).count(),
                "designations": Designation.objects.filter(is_active=True).count(),
            }
        )
