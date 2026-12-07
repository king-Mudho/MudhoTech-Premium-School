from django.db import transaction
from django.db.models import Count, Prefetch
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission

from .models import (
    ClassLevel,
    ClassSection,
    ClassTeacher,
    Section,
    Subject,
    SubjectAllocation,
    TimetableSlot,
)
from .serializers import (
    ClassLevelSerializer,
    ClassSectionSerializer,
    ClassTeacherSerializer,
    DayChoiceSerializer,
    SectionSerializer,
    SubjectAllocationSerializer,
    SubjectSerializer,
    TimetableSlotSerializer,
)
from .services import structure_service, timetable_service


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class SectionViewSet(AuditedViewSet):
    queryset = Section.objects.all()
    serializer_class = SectionSerializer
    permission_module = "academics.section"
    search_fields = ("name",)
    ordering_fields = ("name",)
    filterset_fields = ("is_active",)

    def destroy(self, request, *args, **kwargs):
        section = self.get_object()
        if section.class_sections.exists():
            return build_error(
                "section_in_use",
                "This section is used by one or more class levels.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class ClassLevelViewSet(AuditedViewSet):
    queryset = ClassLevel.objects.prefetch_related(
        Prefetch(
            "class_sections",
            queryset=ClassSection.objects.select_related("class_level", "section"),
        )
    )
    serializer_class = ClassLevelSerializer
    permission_module = "academics.class_level"
    search_fields = ("name",)
    ordering_fields = ("sequence", "name")
    filterset_fields = ("is_active",)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            class_level = structure_service.create_class_level(
                name=serializer.validated_data["name"],
                sequence=serializer.validated_data.get("sequence", 0),
                section_ids=serializer.validated_data["section_ids"],
                user=request.user,
            )
        except structure_service.AcademicStructureError as exc:
            return build_error(exc.code, exc.message)
        return Response(
            self.get_serializer(class_level).data, status=status.HTTP_201_CREATED
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        section_ids = serializer.validated_data.pop("section_ids", None)

        # One change: a refused section change leaves the name as it was too.
        try:
            with transaction.atomic():
                serializer.save(updated_by=request.user)
                if section_ids is not None:
                    structure_service.set_class_level_sections(
                        class_level=instance, section_ids=section_ids, user=request.user
                    )
        except structure_service.AcademicStructureError as exc:
            return build_error(
                exc.code,
                exc.message,
                status_code=status.HTTP_409_CONFLICT
                if exc.code == "class_section_in_use"
                else status.HTTP_400_BAD_REQUEST,
            )

        instance.refresh_from_db()
        return Response(self.get_serializer(instance).data)

    def destroy(self, request, *args, **kwargs):
        try:
            structure_service.delete_class_level(self.get_object())
        except structure_service.AcademicStructureError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClassSectionViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read-only: class-sections are managed through their class level.

    BR-ACAD-009: `?mine=true` returns only the class-sections the caller teaches
    or is class teacher of. This replaces the legacy `role_id == 2` hardcode in
    Class_model::get().
    """

    serializer_class = ClassSectionSerializer
    permission_classes = [HasModulePermission]
    permission_module = "academics.class_level"
    filterset_fields = ("class_level", "section", "is_active")
    ordering_fields = ("class_level__sequence",)

    def get_queryset(self):
        if self.request.query_params.get("mine") == "true":
            return structure_service.own_class_sections(self.request.user)
        return ClassSection.objects.select_related("class_level", "section")

    @extend_schema(parameters=[OpenApiParameter("mine", bool, description="Only my class-sections")])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


class SubjectViewSet(AuditedViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer
    permission_module = "academics.subject"
    search_fields = ("name", "code")
    ordering_fields = ("name", "code")
    filterset_fields = ("subject_type", "is_active")

    def destroy(self, request, *args, **kwargs):
        subject = self.get_object()
        if subject.allocations.exists():
            return build_error(
                "subject_in_use",
                "This subject is allocated to one or more classes.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class SubjectAllocationViewSet(AuditedViewSet):
    queryset = SubjectAllocation.objects.select_related(
        "academic_year", "subject", "teacher", "class_section__class_level",
        "class_section__section",
    )
    serializer_class = SubjectAllocationSerializer
    permission_module = "academics.subject_allocation"
    filterset_fields = ("academic_year", "class_section", "subject", "teacher", "is_active")
    search_fields = ("subject__name", "teacher__first_name", "teacher__last_name")

    def update(self, request, *args, **kwargs):
        """
        BR-ACAD-013/014. Moving an allocation to another teacher, class or year
        moves its timetable slots with it, so each is checked again.
        """
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        moved = SubjectAllocation(
            pk=instance.pk,
            academic_year=data.get("academic_year", instance.academic_year),
            class_section=data.get("class_section", instance.class_section),
            subject=data.get("subject", instance.subject),
            teacher=data.get("teacher", instance.teacher),
        )
        for slot in instance.timetable_slots.all():
            try:
                timetable_service.assert_no_clash(
                    allocation=moved,
                    day_of_week=slot.day_of_week,
                    start_time=slot.start_time,
                    end_time=slot.end_time,
                    room=slot.room,
                    exclude_pk=slot.pk,
                )
            except timetable_service.TimetableClash as exc:
                return build_error(exc.kind, exc.message, status_code=status.HTTP_409_CONFLICT)
        self.perform_update(serializer)
        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):
        allocation = self.get_object()
        if allocation.timetable_slots.exists():
            return build_error(
                "allocation_in_use",
                "This allocation has timetable slots. Remove them first.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class ClassTeacherViewSet(AuditedViewSet):
    queryset = ClassTeacher.objects.select_related(
        "academic_year", "teacher", "class_section__class_level", "class_section__section"
    )
    serializer_class = ClassTeacherSerializer
    permission_module = "academics.class_teacher"
    filterset_fields = ("academic_year", "class_section", "teacher", "is_primary")


class TimetableSlotViewSet(AuditedViewSet):
    queryset = TimetableSlot.objects.select_related(
        "allocation__subject",
        "allocation__teacher",
        "allocation__class_section__class_level",
        "allocation__class_section__section",
    )
    serializer_class = TimetableSlotSerializer
    permission_module = "academics.timetable"
    filterset_fields = ("day_of_week", "allocation", "allocation__academic_year")
    ordering_fields = ("day_of_week", "start_time")

    def _check_clash(self, serializer, exclude_pk=None):
        """BR-ACAD-013/014/015 — the legacy system checked none of these."""
        data = serializer.validated_data
        instance = serializer.instance
        allocation = data.get("allocation") or getattr(instance, "allocation", None)
        try:
            timetable_service.assert_no_clash(
                allocation=allocation,
                day_of_week=data.get(
                    "day_of_week", getattr(instance, "day_of_week", None)
                ),
                start_time=data.get("start_time", getattr(instance, "start_time", None)),
                end_time=data.get("end_time", getattr(instance, "end_time", None)),
                room=data.get("room", getattr(instance, "room", "")),
                exclude_pk=exclude_pk,
            )
        except timetable_service.TimetableClash as exc:
            return build_error(exc.kind, exc.message, status_code=status.HTTP_409_CONFLICT)
        return None

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        clash = self._check_clash(serializer)
        if clash:
            return clash
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        clash = self._check_clash(serializer, exclude_pk=instance.pk)
        if clash:
            return clash
        self.perform_update(serializer)
        return Response(serializer.data)

    @extend_schema(
        summary="Weekly grid for one class-section",
        parameters=[
            OpenApiParameter("class_section", int, required=True),
            OpenApiParameter("academic_year", int, required=True),
        ],
        responses={200: TimetableSlotSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="class-week")
    def class_week(self, request):
        class_section_id = request.query_params.get("class_section")
        academic_year_id = request.query_params.get("academic_year")
        if not class_section_id or not academic_year_id:
            return build_error(
                "missing_parameter",
                "Both class_section and academic_year are required.",
            )
        slots = TimetableSlot.objects.filter(
            allocation__class_section_id=class_section_id,
            allocation__academic_year_id=academic_year_id,
        ).select_related(
            "allocation__subject",
            "allocation__teacher",
            "allocation__class_section__class_level",
            "allocation__class_section__section",
        ).order_by("day_of_week", "start_time")
        return Response(TimetableSlotSerializer(slots, many=True).data)

    @extend_schema(
        summary="Weekly grid for one teacher",
        parameters=[
            OpenApiParameter("teacher", int, required=True),
            OpenApiParameter("academic_year", int, required=True),
        ],
        responses={200: TimetableSlotSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], url_path="teacher-week")
    def teacher_week(self, request):
        teacher_id = request.query_params.get("teacher")
        academic_year_id = request.query_params.get("academic_year")
        if not teacher_id or not academic_year_id:
            return build_error(
                "missing_parameter", "Both teacher and academic_year are required."
            )
        slots = TimetableSlot.objects.filter(
            allocation__teacher_id=teacher_id,
            allocation__academic_year_id=academic_year_id,
        ).select_related(
            "allocation__subject",
            "allocation__class_section__class_level",
            "allocation__class_section__section",
        ).order_by("day_of_week", "start_time")
        return Response(TimetableSlotSerializer(slots, many=True).data)


class DayChoicesView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "academics.timetable"

    @extend_schema(summary="Days of the week", responses={200: DayChoiceSerializer(many=True)})
    def get(self, request):
        return Response(DayChoiceSerializer.choices())


class AcademicSummaryView(APIView):
    """Counts for the academics landing page."""

    permission_classes = [HasModulePermission]
    permission_module = "academics.class_level"

    @extend_schema(summary="Academic structure summary", responses={200: dict})
    def get(self, request):
        return Response(
            {
                "class_levels": ClassLevel.objects.count(),
                "sections": Section.objects.count(),
                "class_sections": ClassSection.objects.count(),
                "subjects": Subject.objects.count(),
                "allocations": SubjectAllocation.objects.count(),
                "timetable_slots": TimetableSlot.objects.count(),
            }
        )
