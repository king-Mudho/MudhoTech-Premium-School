import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.dormitory.models import Hostel, Room, RoomAllocation, RoomType
from apps.dormitory.serializers import (
    AllocateSerializer,
    BoarderRollRowSerializer,
    HostelSerializer,
    HostelSummaryRowSerializer,
    LearnerHistoryRowSerializer,
    OccupancyRowSerializer,
    RoomAllocationSerializer,
    RoomSerializer,
    RoomTypeSerializer,
    TransferSerializer,
    VacateSerializer,
)
from apps.dormitory.services import allocation_service
from apps.dormitory.services.allocation_service import DormitoryError


def _error(exc: DormitoryError):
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


def _lookup(model, pk, label):
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise DormitoryError("not_found", f"That {label} does not exist.")
    return obj


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class HostelViewSet(AuditedViewSet):
    """
    ★ One place hostels are managed, behind one permission.

    MKS had four copies of this controller — `admin/`, `user/`, `parent/` — and
    three of them had the `hasPrivilege` calls deleted. `user/Hostel.php` extends
    bare `CI_Controller`, so it required no login at all and still exposed
    `create`, `edit` and `delete`.
    """

    queryset = Hostel.objects.select_related("warden")
    serializer_class = HostelSerializer
    permission_module = "dormitory.hostel"
    search_fields = ("code", "name")
    filterset_fields = ("hostel_type", "is_active")
    ordering_fields = ("code", "name", "intake")

    def destroy(self, request, *args, **kwargs):
        """A hostel with rooms is deactivated, never deleted."""
        hostel = self.get_object()
        if hostel.rooms.exists():
            return build_error(
                "hostel_has_rooms",
                f"{hostel.name} has rooms and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class RoomTypeViewSet(AuditedViewSet):
    queryset = RoomType.objects.all()
    serializer_class = RoomTypeSerializer
    permission_module = "dormitory.room"
    search_fields = ("name",)
    filterset_fields = ("is_active",)


class RoomViewSet(AuditedViewSet):
    queryset = Room.objects.select_related("hostel", "room_type")
    serializer_class = RoomSerializer
    permission_module = "dormitory.room"
    search_fields = ("room_no", "hostel__name", "hostel__code")
    filterset_fields = ("hostel", "room_type", "is_active")
    ordering_fields = ("room_no", "bed_count", "boarding_fee")

    def destroy(self, request, *args, **kwargs):
        """A room anyone has ever slept in keeps its history."""
        room = self.get_object()
        if room.allocations.exists():
            return build_error(
                "room_has_allocations",
                f"{room.label} has been allocated and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class RoomAllocationViewSet(viewsets.ModelViewSet):
    """
    Who is in which bed.

    ★ MKS had no allocation record at all — `students.hostel_room_id int(11)
    NOT NULL`, one integer overwritten on every move.
    """

    queryset = RoomAllocation.objects.select_related(
        "learner", "room__hostel", "academic_year"
    )
    serializer_class = RoomAllocationSerializer
    permission_classes = [HasModulePermission]
    permission_module = "dormitory.allocation"
    search_fields = (
        "learner__first_name", "learner__last_name", "learner__admission_no",
        "room__room_no",
    )
    filterset_fields = ("room", "academic_year", "learner")
    ordering_fields = ("allocated_on", "vacated_on")
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {"vacate": "change", "transfer": "change"}

    def get_queryset(self):
        queryset = super().get_queryset()
        hostel = self.request.query_params.get("hostel")
        if hostel:
            queryset = queryset.filter(room__hostel_id=hostel)

        current = self.request.query_params.get("current")
        if current == "true":
            queryset = queryset.filter(vacated_on__isnull=True)
        elif current == "false":
            queryset = queryset.filter(vacated_on__isnull=False)
        return queryset

    @extend_schema(
        parameters=[
            OpenApiParameter("hostel", int),
            OpenApiParameter("current", str, description="`true` for occupied beds."),
        ],
        request=AllocateSerializer,
        responses=RoomAllocationSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = AllocateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.schoolsettings.models import AcademicYear

        try:
            allocation = allocation_service.allocate(
                learner=_lookup(Learner, data["learner"], "learner"),
                room=_lookup(Room, data["room"], "room"),
                academic_year=_lookup(
                    AcademicYear, data["academic_year"], "academic year"
                ),
                allocated_on=data.get("allocated_on"),
                note=data.get("note", ""),
                user=request.user,
            )
        except DormitoryError as exc:
            return _error(exc)
        return Response(
            RoomAllocationSerializer(allocation).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=VacateSerializer, responses=RoomAllocationSerializer)
    @action(detail=True, methods=["post"])
    def vacate(self, request, pk=None):
        """
        The learner gives up the bed. `allocated_on` is untouched and the record
        stays — legacy overwrote the one column it had.
        """
        serializer = VacateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            allocation = allocation_service.vacate(
                allocation=self.get_object(),
                vacated_on=data.get("vacated_on"),
                reason=data.get("reason", ""),
                user=request.user,
            )
        except DormitoryError as exc:
            return _error(exc)
        return Response(RoomAllocationSerializer(allocation).data)

    @extend_schema(request=TransferSerializer, responses=RoomAllocationSerializer)
    @action(detail=False, methods=["post"])
    def transfer(self, request):
        serializer = TransferSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            allocation = allocation_service.transfer(
                learner=_lookup(Learner, data["learner"], "learner"),
                to_room=_lookup(Room, data["to_room"], "room"),
                moved_on=data.get("moved_on"),
                reason=data.get("reason", ""),
                note=data.get("note", ""),
                user=request.user,
            )
        except DormitoryError as exc:
            return _error(exc)
        return Response(
            RoomAllocationSerializer(allocation).data, status=status.HTTP_201_CREATED
        )


class BoarderRollView(APIView):
    """
    ★ The report this module exists to put behind a permission.

    `studenthosteldetails()` and `printHostelReport()` are the only two methods
    in `admin/Hostelroom.php` with **no `hasPrivilege` call**, and they list
    every boarder's name, admission number, mobile number and guardian's phone
    number. The class-teacher narrowing beside them is commented out while
    `$carray` is still built from every class.

    Here it needs `dormitory.report`, and `?mine=true` is the narrowing —
    restored, and actually applied.
    """

    permission_classes = [HasModulePermission]
    permission_module = "dormitory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("hostel", int),
            OpenApiParameter("class_section", int),
            OpenApiParameter("as_of", str),
            OpenApiParameter(
                "mine", bool, description="Only learners in my class-sections."
            ),
            OpenApiParameter("export", str),
        ],
        responses=BoarderRollRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        from apps.academics.models import ClassSection
        from apps.academics.services import structure_service

        class_ids = None
        if request.query_params.get("mine") == "true":
            class_ids = list(
                structure_service.own_class_sections(request.user).values_list(
                    "id", flat=True
                )
            )

        result = allocation_service.boarder_roll(
            hostel=Hostel.objects.filter(
                pk=request.query_params.get("hostel")
            ).first(),
            class_section=ClassSection.objects.filter(
                pk=request.query_params.get("class_section")
            ).first(),
            as_of=as_of,
            class_ids=class_ids,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "boarder-roll.csv",
                ["Admission no", "Name", "Gender", "Hostel", "Room", "Room type",
                 "Allocated", "Boarding fee"],
                [
                    [r["admission_no"], r["name"], r["gender"], r["hostel"],
                     r["room_no"], r["room_type"], r["allocated_on"],
                     r["boarding_fee"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class OccupancyView(APIView):
    """
    How full each room is.

    Legacy had no occupancy report: `no_of_bed`, `intake` and
    `cost_per_bed float(10,2)` were all write-only.
    """

    permission_classes = [HasModulePermission]
    permission_module = "dormitory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("hostel", int),
            OpenApiParameter("free", str, description="`true` for rooms with a bed."),
            OpenApiParameter("as_of", str),
            OpenApiParameter("export", str),
        ],
        responses=OccupancyRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        result = allocation_service.occupancy(
            hostel=Hostel.objects.filter(
                pk=request.query_params.get("hostel")
            ).first(),
            free_only=request.query_params.get("free") == "true",
            as_of=as_of,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "hostel-occupancy.csv",
                ["Hostel", "Type", "Room", "Room type", "Beds", "Taken", "Free",
                 "Boarding fee", "Expected fees"],
                [
                    [r["hostel"], r["hostel_type"], r["room_no"], r["room_type"],
                     r["beds"], r["taken"], r["free"], r["boarding_fee"],
                     r["expected_fees"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", "", result["total_beds"],
                    result["total_taken"], result["total_free"], "",
                    result["expected_fees"]]],
            )
        return Response(stringify_decimals(result))


class HostelSummaryView(APIView):
    """One line per house, against the intake legacy never read."""

    permission_classes = [HasModulePermission]
    permission_module = "dormitory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str), OpenApiParameter("export", str)],
        responses=HostelSummaryRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        result = allocation_service.hostel_summary(as_of=as_of)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "hostel-summary.csv",
                ["Code", "Hostel", "Type", "Rooms", "Beds", "Taken", "Free",
                 "Intake", "Over intake"],
                [
                    [r["code"], r["name"], r["hostel_type"], r["rooms"], r["beds"],
                     r["taken"], r["free"], r["intake"],
                     "yes" if r["over_intake"] else ""]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class LearnerHistoryView(APIView):
    """
    Every bed a learner has had — impossible in legacy, which held one room in
    one column and overwrote it on every move.
    """

    permission_classes = [HasModulePermission]
    permission_module = "dormitory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("learner", int, required=True)],
        responses=LearnerHistoryRowSerializer(many=True),
    )
    def get(self, request):
        from apps.learners.models import Learner

        learner = Learner.objects.filter(
            pk=request.query_params.get("learner")
        ).first()
        if learner is None:
            return build_error(
                "learner_required", "Pass ?learner=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            stringify_decimals(allocation_service.learner_history(learner=learner))
        )
