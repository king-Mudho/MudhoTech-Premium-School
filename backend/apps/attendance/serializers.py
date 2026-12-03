from rest_framework import serializers

from .models import AttendanceType, LearnerAttendance, StaffAttendance


class AttendanceTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceType
        fields = (
            "id",
            "code",
            "name",
            "short_code",
            "applies_to",
            "counts_as_absence",
            "is_excluded_from_rate",
            "sequence",
            "is_active",
        )
        read_only_fields = ("code",)

    def validate_short_code(self, value):
        """
        BR-ATT-001. Legacy stored raw HTML here —
        `<b class="text text-success">P</b>`. Plain text only.
        """
        if any(ch in value for ch in "<>"):
            raise serializers.ValidationError(
                "Use plain text only — styling belongs in the interface."
            )
        return value.strip()


class LearnerAttendanceSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(
        source="enrolment.learner.full_name", read_only=True
    )
    admission_no = serializers.CharField(
        source="enrolment.learner.admission_no", read_only=True
    )
    attendance_code = serializers.CharField(
        source="attendance_type.code", read_only=True
    )
    attendance_name = serializers.CharField(
        source="attendance_type.name", read_only=True
    )

    class Meta:
        model = LearnerAttendance
        fields = (
            "id",
            "enrolment",
            "learner_name",
            "admission_no",
            "date",
            "attendance_type",
            "attendance_code",
            "attendance_name",
            "remark",
        )


class StaffAttendanceSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.full_name", read_only=True)
    employee_id = serializers.CharField(source="staff.employee_id", read_only=True)
    attendance_code = serializers.CharField(
        source="attendance_type.code", read_only=True
    )
    attendance_name = serializers.CharField(
        source="attendance_type.name", read_only=True
    )

    class Meta:
        model = StaffAttendance
        fields = (
            "id",
            "staff",
            "staff_name",
            "employee_id",
            "date",
            "attendance_type",
            "attendance_code",
            "attendance_name",
            "remark",
        )


class RegisterRowSerializer(serializers.Serializer):
    """One learner's line on the register sheet."""

    enrolment = serializers.IntegerField()
    learner_id = serializers.IntegerField()
    learner_name = serializers.CharField()
    admission_no = serializers.CharField()
    roll_no = serializers.CharField(allow_blank=True)
    attendance_type = serializers.IntegerField(allow_null=True)
    attendance_code = serializers.CharField(allow_null=True)
    remark = serializers.CharField(allow_blank=True)
    marked = serializers.BooleanField()


class MarkEntrySerializer(serializers.Serializer):
    enrolment = serializers.IntegerField()
    attendance_type = serializers.IntegerField()
    remark = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        ref_name = "AttendanceMarkEntry"


class MarkRegisterSerializer(serializers.Serializer):
    academic_year = serializers.IntegerField()
    class_section = serializers.IntegerField()
    date = serializers.DateField()
    entries = MarkEntrySerializer(many=True)

    def validate_entries(self, value):
        if not value:
            raise serializers.ValidationError("Provide at least one learner.")
        seen = {entry["enrolment"] for entry in value}
        if len(seen) != len(value):
            raise serializers.ValidationError(
                "The same learner appears more than once."
            )
        return value


class MarkHolidaySerializer(serializers.Serializer):
    academic_year = serializers.IntegerField()
    class_section = serializers.IntegerField()
    date = serializers.DateField()
    remark = serializers.CharField(required=False, allow_blank=True, default="")


class StaffMarkEntrySerializer(serializers.Serializer):
    staff = serializers.IntegerField()
    attendance_type = serializers.IntegerField()
    remark = serializers.CharField(required=False, allow_blank=True, default="")


class MarkStaffRegisterSerializer(serializers.Serializer):
    date = serializers.DateField()
    entries = StaffMarkEntrySerializer(many=True)

    def validate_entries(self, value):
        if not value:
            raise serializers.ValidationError("Provide at least one staff member.")
        return value
