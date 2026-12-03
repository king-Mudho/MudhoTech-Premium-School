from rest_framework import serializers

from apps.medical.models import (
    AllergyType,
    MedicalAccessLog,
    MedicalAlert,
    MedicalPractitioner,
    MedicalRecord,
)


class MedicalPractitionerSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalPractitioner
        fields = (
            "id", "name", "practice_name", "phone", "email", "address", "notes",
            "is_active",
        )


class AllergyTypeSerializer(serializers.ModelSerializer):
    alert_count = serializers.IntegerField(source="alerts.count", read_only=True)

    class Meta:
        model = AllergyType
        fields = ("id", "name", "description", "is_active", "alert_count")


class MedicalAlertSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    severity_display = serializers.CharField(
        source="get_severity_display", read_only=True
    )
    allergy_name = serializers.CharField(source="allergy_type.name", read_only=True)
    is_staff_visible = serializers.BooleanField(read_only=True)

    class Meta:
        model = MedicalAlert
        fields = (
            "id", "learner", "learner_name", "admission_no", "kind", "kind_display",
            "allergy_type", "allergy_name", "summary", "severity",
            "severity_display", "action_required", "medication_location",
            "starts_on", "ends_on", "is_active", "is_staff_visible",
        )
        # Withdrawing is what sets these; they are not edited in place.
        read_only_fields = ("is_active", "ends_on")

    def validate(self, attrs):
        instance = self.instance
        if instance is None:
            return attrs
        kind = attrs.get("kind", instance.kind)
        allergy = attrs.get("allergy_type", instance.allergy_type)
        severity = attrs.get("severity", instance.severity)
        action = attrs.get("action_required", instance.action_required)
        starts = attrs.get("starts_on", instance.starts_on)
        learner = attrs.get("learner", instance.learner)
        if kind == "allergy" and allergy is None:
            raise serializers.ValidationError({"allergy_type": "An allergy alert must name the allergy."})
        if severity in ("severe", "life_threatening") and not action.strip():
            raise serializers.ValidationError({"action_required": "A severe alert must say what to do."})
        if starts and instance.ends_on and starts > instance.ends_on:
            raise serializers.ValidationError({"starts_on": "An alert cannot start after it ends."})
        if learner.pk != instance.learner_id and instance.records.exclude(learner=learner).exists():
            raise serializers.ValidationError({"learner": "This alert has clinical records for another learner."})
        return attrs


class RaiseAlertSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    kind = serializers.ChoiceField(
        choices=["allergy", "condition", "medication", "dietary"]
    )
    summary = serializers.CharField(max_length=200)
    severity = serializers.ChoiceField(
        choices=["low", "moderate", "severe", "life_threatening"],
        required=False,
        default="moderate",
    )
    allergy_type = serializers.IntegerField(required=False, allow_null=True)
    #: Required for severe and life-threatening — enforced by the service.
    action_required = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    medication_location = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=200
    )
    starts_on = serializers.DateField(required=False, allow_null=True)
    ends_on = serializers.DateField(required=False, allow_null=True)


class WithdrawAlertSerializer(serializers.Serializer):
    ended_on = serializers.DateField(required=False)


class MedicalRecordSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    practitioner_name = serializers.CharField(
        source="practitioner.name", read_only=True
    )

    class Meta:
        model = MedicalRecord
        fields = (
            "id", "learner", "learner_name", "admission_no", "practitioner",
            "practitioner_name", "alert", "recorded_on", "condition", "duration",
            "symptoms", "treatment", "outcome", "follow_up_on", "reported_by",
        )

    def validate(self, attrs):
        instance = self.instance
        if instance is None:
            return attrs
        learner = attrs.get("learner", instance.learner)
        alert = attrs.get("alert", instance.alert)
        recorded_on = attrs.get("recorded_on", instance.recorded_on)
        follow_up_on = attrs.get("follow_up_on", instance.follow_up_on)
        if alert is not None and alert.learner_id != learner.pk:
            raise serializers.ValidationError({"alert": "The alert belongs to a different learner."})
        if follow_up_on and follow_up_on < recorded_on:
            raise serializers.ValidationError({"follow_up_on": "A follow-up cannot be before the consultation."})
        return attrs


class RecordConsultationSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    condition = serializers.CharField(max_length=200)
    recorded_on = serializers.DateField(required=False)
    practitioner = serializers.IntegerField(required=False, allow_null=True)
    alert = serializers.IntegerField(required=False, allow_null=True)
    duration = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    symptoms = serializers.CharField(required=False, allow_blank=True, default="")
    treatment = serializers.CharField(required=False, allow_blank=True, default="")
    outcome = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    follow_up_on = serializers.DateField(required=False, allow_null=True)
    reported_by = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )


class MedicalAccessLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = MedicalAccessLog
        fields = (
            "id", "user", "username", "learner", "learner_name", "action",
            "action_display", "record", "accessed_at", "note",
        )
        read_only_fields = fields


# ------------------------------------------------------- report response shapes


class StaffAlertRowSerializer(serializers.Serializer):
    """
    ★ What a class teacher is shown — deliberately not the clinical record.
    """

    alert = serializers.IntegerField()
    learner = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    kind = serializers.CharField()
    summary = serializers.CharField()
    severity = serializers.CharField()
    severity_display = serializers.CharField()
    action_required = serializers.CharField()
    medication_location = serializers.CharField()


class MedicalHistoryRowSerializer(serializers.Serializer):
    record = serializers.IntegerField()
    recorded_on = serializers.DateField()
    condition = serializers.CharField()
    duration = serializers.CharField()
    practitioner = serializers.CharField()
    symptoms = serializers.CharField()
    treatment = serializers.CharField()
    outcome = serializers.CharField()
    follow_up_on = serializers.DateField(allow_null=True)
    reported_by = serializers.CharField()


class FollowUpRowSerializer(serializers.Serializer):
    record = serializers.IntegerField()
    learner = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    condition = serializers.CharField()
    recorded_on = serializers.DateField()
    follow_up_on = serializers.DateField()
    days_overdue = serializers.IntegerField()
    practitioner = serializers.CharField()


class AccessReportRowSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    user = serializers.CharField()
    learner = serializers.CharField()
    admission_no = serializers.CharField()
    action = serializers.CharField()
    accessed_at = serializers.DateTimeField()
    note = serializers.CharField()
