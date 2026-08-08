from rest_framework import serializers

from apps.academics.models import (
    ClassLevel,
    ClassSection,
    ClassTeacher,
    DayOfWeek,
    Section,
    Subject,
    SubjectAllocation,
    TimetableSlot,
)


class SectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Section
        fields = ("id", "name", "is_active")


class ClassSectionSerializer(serializers.ModelSerializer):
    class_level_name = serializers.CharField(source="class_level.name", read_only=True)
    section_name = serializers.CharField(source="section.name", read_only=True)
    label = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = ClassSection
        fields = (
            "id",
            "class_level",
            "class_level_name",
            "section",
            "section_name",
            "label",
            "is_active",
        )


class ClassLevelSerializer(serializers.ModelSerializer):
    """
    BR-ACAD-002: `section_ids` is required on create — a class level with no
    sections has nothing to enrol into. The legacy form required `sections[]`
    for the same reason.
    """

    class_sections = ClassSectionSerializer(many=True, read_only=True)
    section_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )

    class Meta:
        model = ClassLevel
        fields = (
            "id",
            "name",
            "sequence",
            "is_active",
            "class_sections",
            "section_ids",
        )

    def validate_section_ids(self, value):
        if not value:
            raise serializers.ValidationError("Select at least one section.")
        if len(set(value)) != len(value):
            raise serializers.ValidationError("Duplicate sections selected.")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("section_ids"):
            raise serializers.ValidationError(
                {"section_ids": ["Select at least one section."]}
            )
        return attrs


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ("id", "name", "code", "subject_type", "is_active")

    def validate_code(self, value):
        return (value or "").strip().upper()


class SubjectAllocationSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher.full_name", read_only=True)
    class_section_label = serializers.CharField(
        source="class_section.__str__", read_only=True
    )
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )

    class Meta:
        model = SubjectAllocation
        fields = (
            "id",
            "academic_year",
            "academic_year_name",
            "class_section",
            "class_section_label",
            "subject",
            "subject_name",
            "teacher",
            "teacher_name",
            "note",
            "is_active",
        )

    def validate_teacher(self, value):
        if value.user_type != "staff":
            raise serializers.ValidationError("Only staff members can be allocated subjects.")
        return value


class ClassTeacherSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(source="teacher.full_name", read_only=True)
    class_section_label = serializers.CharField(
        source="class_section.__str__", read_only=True
    )

    class Meta:
        model = ClassTeacher
        fields = (
            "id",
            "academic_year",
            "class_section",
            "class_section_label",
            "teacher",
            "teacher_name",
            "is_primary",
        )

    def validate_teacher(self, value):
        if value.user_type != "staff":
            raise serializers.ValidationError("Only staff members can be class teachers.")
        return value


class TimetableSlotSerializer(serializers.ModelSerializer):
    day_name = serializers.CharField(source="get_day_of_week_display", read_only=True)
    subject_name = serializers.CharField(source="allocation.subject.name", read_only=True)
    teacher_name = serializers.CharField(
        source="allocation.teacher.full_name", read_only=True
    )
    class_section_label = serializers.CharField(
        source="allocation.class_section.__str__", read_only=True
    )

    class Meta:
        model = TimetableSlot
        fields = (
            "id",
            "allocation",
            "day_of_week",
            "day_name",
            "start_time",
            "end_time",
            "room",
            "subject_name",
            "teacher_name",
            "class_section_label",
        )

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if start and end and end <= start:
            raise serializers.ValidationError(
                {"end_time": ["End time must be after the start time."]}
            )
        return attrs


class DayChoiceSerializer(serializers.Serializer):
    """Static reference data so the frontend never hardcodes day names."""

    value = serializers.IntegerField()
    label = serializers.CharField()

    @staticmethod
    def choices():
        return [{"value": v, "label": l} for v, l in DayOfWeek.choices]
