from rest_framework import serializers
from apps.downloads.services.download_service import DownloadError, validate_upload

from .models import EvaluationStatus, Homework, HomeworkEvaluation


class HomeworkSerializer(serializers.ModelSerializer):
    class_section_label = serializers.CharField(
        source="class_section.__str__", read_only=True
    )
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    assigned_by_name = serializers.CharField(
        source="assigned_by.full_name", read_only=True, default=None
    )
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )
    is_overdue = serializers.BooleanField(read_only=True)
    evaluated_count = serializers.SerializerMethodField()

    class Meta:
        model = Homework
        fields = (
            "id",
            "academic_year",
            "academic_year_name",
            "class_section",
            "class_section_label",
            "subject",
            "subject_name",
            "assigned_by",
            "assigned_by_name",
            "title",
            "description",
            "attachment",
            "assigned_on",
            "due_on",
            "is_active",
            "is_overdue",
            "evaluated_count",
        )

    def get_evaluated_count(self, obj) -> int:
        return obj.evaluations.count()

    def validate_attachment(self, value):
        if value:
            try:
                validate_upload(filename=value.name, size_bytes=value.size)
            except DownloadError as exc:
                raise serializers.ValidationError(exc.message) from exc
        return value

    def validate(self, attrs):
        assigned_on = attrs.get("assigned_on") or getattr(
            self.instance, "assigned_on", None
        )
        due_on = attrs.get("due_on") or getattr(self.instance, "due_on", None)
        if assigned_on and due_on and due_on < assigned_on:
            raise serializers.ValidationError(
                {"due_on": ["The due date cannot be before the date assigned."]}
            )
        return attrs


class HomeworkEvaluationSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(
        source="enrolment.learner.full_name", read_only=True
    )
    admission_no = serializers.CharField(
        source="enrolment.learner.admission_no", read_only=True
    )
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = HomeworkEvaluation
        fields = (
            "id",
            "homework",
            "enrolment",
            "learner_name",
            "admission_no",
            "status",
            "status_display",
            "remark",
            "evaluated_on",
            "evaluated_by",
        )


class EvaluationSheetRowSerializer(serializers.Serializer):
    enrolment = serializers.IntegerField()
    learner_name = serializers.CharField()
    admission_no = serializers.CharField()
    roll_no = serializers.CharField(allow_blank=True)
    status = serializers.CharField(allow_null=True)
    remark = serializers.CharField(allow_blank=True)
    evaluated = serializers.BooleanField()


class EvaluationEntrySerializer(serializers.Serializer):
    enrolment = serializers.IntegerField()
    status = serializers.ChoiceField(choices=EvaluationStatus.choices)
    remark = serializers.CharField(required=False, allow_blank=True, default="")


class RecordEvaluationsSerializer(serializers.Serializer):
    entries = EvaluationEntrySerializer(many=True)

    def validate_entries(self, value):
        if not value:
            raise serializers.ValidationError("Provide at least one learner.")
        seen = {entry["enrolment"] for entry in value}
        if len(seen) != len(value):
            raise serializers.ValidationError(
                "The same learner appears more than once."
            )
        return value
