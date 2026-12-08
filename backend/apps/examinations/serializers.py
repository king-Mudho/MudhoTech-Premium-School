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


# ------------------------------------------------------------------ report cards

from .models import ReportCard  # noqa: E402


class ReportCardSerializer(serializers.ModelSerializer):
    learner = serializers.CharField(source="enrolment.learner.full_name", read_only=True)
    learner_id = serializers.IntegerField(source="enrolment.learner_id", read_only=True)
    admission_no = serializers.CharField(source="enrolment.learner.admission_no", read_only=True)
    class_section = serializers.CharField(source="enrolment.class_section", read_only=True)
    class_section_id = serializers.IntegerField(source="enrolment.class_section_id", read_only=True)
    exam_name = serializers.CharField(source="exam.name", read_only=True, default=None)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    annual_exams = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    published_by_name = serializers.CharField(source="published_by.full_name", read_only=True, default=None)
    supersedes = serializers.PrimaryKeyRelatedField(read_only=True)
    page_count = serializers.SerializerMethodField()

    class Meta:
        model = ReportCard
        fields = (
            "id", "enrolment", "learner", "learner_id", "admission_no", "class_section", "class_section_id",
            "academic_year", "academic_year_name", "kind", "level", "exam", "exam_name", "annual_exams",
            "status", "version", "supersedes", "correction_reason", "notes", "class_teacher_comment",
            "headteacher_comment", "next_term_begins", "artwork_sha256", "layout_revision",
            "published_on", "published_by_name", "page_count",
        )
        read_only_fields = tuple(f for f in fields if f not in (
            "notes", "class_teacher_comment", "headteacher_comment", "next_term_begins", "level"))

    def get_page_count(self, obj) -> int:
        return len(obj.pages) if obj.pages else 0


class PrepareReportCardsSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ReportCard.Kind.choices)
    level = serializers.ChoiceField(choices=ReportCard.Level.choices)
    exam = serializers.IntegerField(required=False, allow_null=True)
    exams = serializers.ListField(child=serializers.IntegerField(), required=False, max_length=6)
    enrolment = serializers.IntegerField(required=False, allow_null=True)
    class_section = serializers.IntegerField(required=False, allow_null=True)
    academic_year = serializers.IntegerField(required=False, allow_null=True)

    def validate(self, attrs):
        if bool(attrs.get("enrolment")) == bool(attrs.get("class_section")):
            raise serializers.ValidationError("Give either one learner's enrolment or a class, not both.")
        if attrs.get("class_section") and not attrs.get("academic_year"):
            raise serializers.ValidationError({"academic_year": "Required when preparing a whole class."})
        if attrs["kind"] == "term" and not attrs.get("exam"):
            raise serializers.ValidationError({"exam": "Required for a term report."})
        if attrs["kind"] == "annual" and not attrs.get("exams"):
            raise serializers.ValidationError({"exams": "Choose one exam for each term."})
        return attrs


class CorrectReportCardSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=400)


class ReportPagesSerializer(serializers.Serializer):
    pages = serializers.ListField(child=serializers.CharField())
    warnings = serializers.ListField(child=serializers.CharField())
    status = serializers.CharField()
    width_mm = serializers.FloatField()
    height_mm = serializers.FloatField()
