from rest_framework import serializers

from apps.discipline.models import (
    Incident,
    IncidentAction,
    IncidentCategory,
    IncidentType,
)


class IncidentCategorySerializer(serializers.ModelSerializer):
    type_count = serializers.IntegerField(source="types.count", read_only=True)

    class Meta:
        model = IncidentCategory
        fields = ("id", "name", "description", "is_active", "type_count")


class IncidentTypeSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    default_severity_display = serializers.CharField(
        source="get_default_severity_display", read_only=True
    )
    label = serializers.CharField(read_only=True)

    class Meta:
        model = IncidentType
        fields = (
            "id", "category", "category_name", "name", "description",
            "default_severity", "default_severity_display", "is_active", "label",
        )


class IncidentActionSerializer(serializers.ModelSerializer):
    taken_by_name = serializers.CharField(source="taken_by.full_name", read_only=True)

    class Meta:
        model = IncidentAction
        fields = (
            "id", "incident", "taken_on", "action", "detail", "taken_by",
            "taken_by_name",
        )
        read_only_fields = ("incident",)


class IncidentSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    type_label = serializers.CharField(source="incident_type.label", read_only=True)
    category_name = serializers.CharField(
        source="incident_type.category.name", read_only=True
    )
    severity_display = serializers.CharField(
        source="get_severity_display", read_only=True
    )
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    reported_by_name = serializers.CharField(
        source="reported_by.full_name", read_only=True
    )
    reported_to_name = serializers.CharField(
        source="reported_to.full_name", read_only=True
    )
    actions = IncidentActionSerializer(many=True, read_only=True)
    #: Both derived from the status — there is no separate flag.
    is_open = serializers.BooleanField(read_only=True)
    needs_follow_up = serializers.BooleanField(read_only=True)

    class Meta:
        model = Incident
        fields = (
            "id", "reference", "learner", "learner_name", "admission_no",
            "class_section", "academic_year", "incident_type", "type_label",
            "category_name", "severity", "severity_display", "occurred_on",
            "location", "description", "reported_by", "reported_by_name",
            "reported_to", "reported_to_name", "status", "status_display",
            "action_taken", "outcome", "resolved_on", "resolved_by",
            "withdrawn_reason", "guardian_informed_on", "actions", "is_open",
            "needs_follow_up",
        )
        # Closing is what writes these; they are not edited in place.
        read_only_fields = (
            "reference", "status", "outcome", "resolved_on", "resolved_by",
            "withdrawn_reason", "guardian_informed_on",
        )


class LogIncidentSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    incident_type = serializers.IntegerField()
    academic_year = serializers.IntegerField()
    description = serializers.CharField()
    occurred_on = serializers.DateField(required=False)
    #: Defaults from the type; a reporter can raise it.
    severity = serializers.ChoiceField(
        choices=["minor", "moderate", "serious", "critical"], required=False
    )
    class_section = serializers.IntegerField(required=False, allow_null=True)
    location = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    reported_by = serializers.IntegerField(required=False, allow_null=True)
    reported_to = serializers.IntegerField(required=False, allow_null=True)


class AddActionSerializer(serializers.Serializer):
    action = serializers.CharField(max_length=400)
    taken_on = serializers.DateField(required=False)
    detail = serializers.CharField(required=False, allow_blank=True, default="")
    taken_by = serializers.IntegerField(required=False, allow_null=True)


class ResolveIncidentSerializer(serializers.Serializer):
    """A serious or critical incident must record how it ended."""

    outcome = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    resolved_on = serializers.DateField(required=False)
    resolved_by = serializers.IntegerField(required=False, allow_null=True)


class WithdrawIncidentSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=400)


class GuardianInformedSerializer(serializers.Serializer):
    informed_on = serializers.DateField(required=False)


# ------------------------------------------------------- report response shapes


class IncidentLogRowSerializer(serializers.Serializer):
    incident = serializers.IntegerField()
    reference = serializers.CharField()
    learner = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    class_section = serializers.CharField()
    category = serializers.CharField()
    type = serializers.CharField()
    severity = serializers.CharField()
    severity_display = serializers.CharField()
    occurred_on = serializers.DateField()
    status = serializers.CharField()
    status_display = serializers.CharField()
    reported_by = serializers.CharField()
    guardian_informed_on = serializers.DateField(allow_null=True)


class DisciplineFollowUpRowSerializer(serializers.Serializer):
    incident = serializers.IntegerField()
    reference = serializers.CharField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    type = serializers.CharField()
    severity = serializers.CharField()
    severity_display = serializers.CharField()
    occurred_on = serializers.DateField()
    days_open = serializers.IntegerField()
    guardian_informed = serializers.BooleanField()


class LearnerRecordRowSerializer(serializers.Serializer):
    incident = serializers.IntegerField()
    reference = serializers.CharField()
    category = serializers.CharField()
    type = serializers.CharField()
    severity = serializers.CharField()
    severity_display = serializers.CharField()
    occurred_on = serializers.DateField()
    description = serializers.CharField()
    status = serializers.CharField()
    status_display = serializers.CharField()
    outcome = serializers.CharField()
    resolved_on = serializers.DateField(allow_null=True)
    withdrawn_reason = serializers.CharField()
    actions = serializers.ListField(child=serializers.DictField())


class TypeSummaryRowSerializer(serializers.Serializer):
    type = serializers.IntegerField()
    category = serializers.CharField()
    name = serializers.CharField()
    default_severity = serializers.CharField()
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    closed = serializers.IntegerField()
