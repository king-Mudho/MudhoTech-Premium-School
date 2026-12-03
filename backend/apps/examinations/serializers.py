from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from .models import Exam, ExamPaper, ExamResult


class ExamPublicationSerializer(serializers.Serializer):
    """Request schema for the approval-only publication action."""
    is_published = serializers.BooleanField(required=False, default=True)


class ExamSerializer(serializers.ModelSerializer):
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )
    term_name = serializers.CharField(source="term.name", read_only=True, default=None)
    paper_count = serializers.IntegerField(source="papers.count", read_only=True)

    class Meta:
        model = Exam
        fields = (
            "id",
            "academic_year",
            "academic_year_name",
            "term",
            "term_name",
            "name",
            "note",
            "is_published",
            "is_active",
            "paper_count",
        )

    def validate(self, attrs):
        # Ordinary create/update must not bypass the approval-only publish
        # action. On updates, require approval whenever the field is supplied,
        # even if it currently matches, to avoid a stale-read race.
        publication_requested = "is_published" in attrs and (self.instance is not None or attrs["is_published"])
        if publication_requested:
            request = self.context.get("request")
            if not request or not request.user.has_module_action("examinations.exam", "approve"):
                raise PermissionDenied("Exam publication requires approval permission.")
        term = attrs.get("term") or getattr(self.instance, "term", None)
        year = attrs.get("academic_year") or getattr(
            self.instance, "academic_year", None
        )
        if term and year and term.year_id != year.pk:
            raise serializers.ValidationError(
                {"term": ["That term does not belong to the selected academic year."]}
            )
        return attrs


class ExamPaperSerializer(serializers.ModelSerializer):
    exam_name = serializers.CharField(source="exam.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    class_section_label = serializers.CharField(
        source="class_section.__str__", read_only=True
    )
    result_count = serializers.IntegerField(source="results.count", read_only=True)

    class Meta:
        model = ExamPaper
        fields = (
            "id",
            "exam",
            "exam_name",
            "class_section",
            "class_section_label",
            "subject",
            "subject_name",
            "date_of_exam",
            "start_time",
            "end_time",
            "room",
            "full_marks",
            "pass_marks",
            "note",
            "is_active",
            "result_count",
        )

    def validate(self, attrs):
        full = attrs.get("full_marks", getattr(self.instance, "full_marks", None))
        passing = attrs.get("pass_marks", getattr(self.instance, "pass_marks", None))
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))

        errors = {}
        if full is not None and passing is not None and passing > full:
            errors["pass_marks"] = ["The pass mark cannot exceed the full mark."]
        if full is not None and full <= 0:
            errors["full_marks"] = ["The full mark must be greater than zero."]
        if start and end and end <= start:
            errors["end_time"] = ["End time must be after the start time."]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class ExamResultSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(
        source="enrolment.learner.full_name", read_only=True
    )
    admission_no = serializers.CharField(
        source="enrolment.learner.admission_no", read_only=True
    )
    subject_name = serializers.CharField(source="paper.subject.name", read_only=True)
    full_marks = serializers.DecimalField(
        source="paper.full_marks", max_digits=7, decimal_places=2, read_only=True
    )
    percentage = serializers.SerializerMethodField()
    passed = serializers.BooleanField(read_only=True)

    class Meta:
        model = ExamResult
        fields = (
            "id",
            "paper",
            "enrolment",
            "learner_name",
            "admission_no",
            "subject_name",
            "marks_obtained",
            "full_marks",
            "was_present",
            "percentage",
            "passed",
            "note",
        )

    def get_percentage(self, obj) -> str | None:
        value = obj.percentage
        return str(round(value, 2)) if value is not None else None


class MarksSheetRowSerializer(serializers.Serializer):
    enrolment = serializers.IntegerField()
    learner_name = serializers.CharField()
    admission_no = serializers.CharField()
    roll_no = serializers.CharField(allow_blank=True)
    marks_obtained = serializers.CharField(allow_null=True)
    was_present = serializers.BooleanField()
    note = serializers.CharField(allow_blank=True)
    marked = serializers.BooleanField()


class MarkEntrySerializer(serializers.Serializer):
    enrolment = serializers.IntegerField()
    #: Null when the learner was absent — never zero (BR-EXM-006).
    marks_obtained = serializers.DecimalField(
        max_digits=7, decimal_places=2, required=False, allow_null=True
    )
    was_present = serializers.BooleanField(default=True)
    note = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        ref_name = "ExaminationMarkEntry"


class RecordMarksSerializer(serializers.Serializer):
    entries = MarkEntrySerializer(many=True)

    def validate_entries(self, value):
        if not value:
            raise serializers.ValidationError("Provide at least one learner.")
        seen = {entry["enrolment"] for entry in value}
        if len(seen) != len(value):
            raise serializers.ValidationError("The same learner appears more than once.")
        return value
