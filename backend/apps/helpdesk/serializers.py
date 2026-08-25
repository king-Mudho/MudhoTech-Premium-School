from rest_framework import serializers

from apps.helpdesk.models import (
    ActivityNote,
    Complaint,
    ComplaintType,
    Enquiry,
    EnquirySource,
    PhoneCall,
    PostalItem,
    ReferenceSource,
    VisitPurpose,
    VisitorLog,
)


# --------------------------------------------------------------- the lookups


class ReferenceSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReferenceSource
        fields = ("id", "name", "description", "is_active")


class VisitPurposeSerializer(serializers.ModelSerializer):
    class Meta:
        model = VisitPurpose
        fields = ("id", "name", "description", "is_active")


class ComplaintTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplaintType
        fields = ("id", "name", "description", "is_active")


# ------------------------------------------------------------------- notes


class ActivityNoteSerializer(serializers.ModelSerializer):
    noted_by_name = serializers.CharField(source="noted_by.full_name", read_only=True)

    class Meta:
        model = ActivityNote
        fields = (
            "id", "enquiry", "complaint", "noted_on", "note", "noted_by",
            "noted_by_name",
        )
        read_only_fields = ("enquiry", "complaint")


class AddNoteSerializer(serializers.Serializer):
    note = serializers.CharField()
    noted_on = serializers.DateField(required=False)
    noted_by = serializers.IntegerField(required=False, allow_null=True)


class AssignSerializer(serializers.Serializer):
    staff = serializers.IntegerField()


# --------------------------------------------------------------- enquiries


class EnquirySerializer(serializers.ModelSerializer):
    source_display = serializers.CharField(source="get_source_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    reference_source_name = serializers.CharField(
        source="reference_source.name", read_only=True
    )
    class_level_name = serializers.CharField(source="class_level.name", read_only=True)
    assigned_to_name = serializers.CharField(
        source="assigned_to.full_name", read_only=True
    )
    notes = ActivityNoteSerializer(many=True, read_only=True)
    #: Derived from the status — there is no flag.
    is_open = serializers.BooleanField(read_only=True)

    class Meta:
        model = Enquiry
        fields = (
            "id", "reference", "name", "contact", "email", "address", "source",
            "source_display", "reference_source", "reference_source_name",
            "class_level", "class_level_name", "number_of_children",
            "enquired_on", "description", "assigned_to", "assigned_to_name",
            "status", "status_display", "follow_up_on", "outcome", "closed_on",
            "admitted_learner", "notes", "is_open",
        )
        # Closing writes these; they are not edited in place.
        read_only_fields = (
            "reference", "status", "outcome", "closed_on", "admitted_learner",
        )


class LogEnquirySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    enquired_on = serializers.DateField(required=False)
    contact = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=30
    )
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    address = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    #: The model's own choices, not a copy of them.
    source = serializers.ChoiceField(choices=EnquirySource.choices, required=False)
    reference_source = serializers.IntegerField(required=False, allow_null=True)
    class_level = serializers.IntegerField(required=False, allow_null=True)
    number_of_children = serializers.IntegerField(required=False, default=1, min_value=1)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    assigned_to = serializers.IntegerField(required=False, allow_null=True)
    #: Nullable — legacy's was `NOT NULL` with no default.
    follow_up_on = serializers.DateField(required=False, allow_null=True)


class CloseEnquirySerializer(serializers.Serializer):
    outcome = serializers.CharField(max_length=400)
    closed_on = serializers.DateField(required=False)
    admitted_learner = serializers.IntegerField(required=False, allow_null=True)


# --------------------------------------------------------------- complaints


class ComplaintSerializer(serializers.ModelSerializer):
    complaint_type_name = serializers.CharField(
        source="complaint_type.name", read_only=True
    )
    source_display = serializers.CharField(source="get_source_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    assigned_to_name = serializers.CharField(
        source="assigned_to.full_name", read_only=True
    )
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    notes = ActivityNoteSerializer(many=True, read_only=True)
    is_open = serializers.BooleanField(read_only=True)
    #: Derived — legacy had no due date to be late against.
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Complaint
        fields = (
            "id", "reference", "complaint_type", "complaint_type_name", "source",
            "source_display", "name", "contact", "email", "learner",
            "learner_name", "received_on", "description", "assigned_to",
            "assigned_to_name", "status", "status_display", "due_on",
            "resolution", "resolved_on", "attachment", "notes", "is_open",
            "is_overdue",
        )
        read_only_fields = ("reference", "status", "resolution", "resolved_on")


class LogComplaintSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    complaint_type = serializers.IntegerField()
    description = serializers.CharField()
    received_on = serializers.DateField(required=False)
    contact = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=30
    )
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    learner = serializers.IntegerField(required=False, allow_null=True)
    #: The model's own choices, not a copy of them.
    source = serializers.ChoiceField(choices=EnquirySource.choices, required=False)
    assigned_to = serializers.IntegerField(required=False, allow_null=True)
    due_on = serializers.DateField(required=False, allow_null=True)


class ResolveComplaintSerializer(serializers.Serializer):
    resolution = serializers.CharField(max_length=400)
    resolved_on = serializers.DateField(required=False)


# ---------------------------------------------------------------- visitors


class VisitorLogSerializer(serializers.ModelSerializer):
    purpose_name = serializers.CharField(source="purpose.name", read_only=True)
    #: Both derived from real timestamps — legacy stored the times as varchar(20).
    is_on_site = serializers.BooleanField(read_only=True)
    minutes_on_site = serializers.IntegerField(read_only=True)

    class Meta:
        model = VisitorLog
        fields = (
            "id", "name", "contact", "email", "purpose", "purpose_name",
            "visiting", "id_proof", "number_of_people", "signed_in_at",
            "signed_out_at", "note", "is_on_site", "minutes_on_site",
        )
        read_only_fields = ("signed_out_at",)


class SignInSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    purpose = serializers.IntegerField()
    signed_in_at = serializers.DateTimeField(required=False)
    contact = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=30
    )
    email = serializers.EmailField(required=False, allow_blank=True, default="")
    visiting = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    id_proof = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    number_of_people = serializers.IntegerField(required=False, default=1, min_value=1)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class SignOutSerializer(serializers.Serializer):
    signed_out_at = serializers.DateTimeField(required=False)


# -------------------------------------------------------------- calls, post


class PhoneCallSerializer(serializers.ModelSerializer):
    direction_display = serializers.CharField(
        source="get_direction_display", read_only=True
    )
    assigned_to_name = serializers.CharField(
        source="assigned_to.full_name", read_only=True
    )

    class Meta:
        model = PhoneCall
        fields = (
            "id", "name", "contact", "direction", "direction_display", "called_on",
            "duration_minutes", "description", "follow_up_on", "note",
            "assigned_to", "assigned_to_name",
        )


class PostalItemSerializer(serializers.ModelSerializer):
    direction_display = serializers.CharField(
        source="get_direction_display", read_only=True
    )

    class Meta:
        model = PostalItem
        fields = (
            "id", "reference_no", "direction", "direction_display", "from_title",
            "to_title", "address", "posted_on", "note", "attachment",
        )


# ------------------------------------------------------- report response shapes


class OnSiteRowSerializer(serializers.Serializer):
    visit = serializers.IntegerField()
    name = serializers.CharField()
    purpose = serializers.CharField()
    visiting = serializers.CharField()
    contact = serializers.CharField()
    number_of_people = serializers.IntegerField()
    signed_in_at = serializers.DateTimeField()
    minutes_so_far = serializers.IntegerField()


class OpenTicketRowSerializer(serializers.Serializer):
    kind = serializers.CharField()
    id = serializers.IntegerField()
    reference = serializers.CharField()
    name = serializers.CharField()
    subject = serializers.CharField()
    status = serializers.CharField()
    status_display = serializers.CharField()
    assigned_to = serializers.CharField()
    raised_on = serializers.DateField()
    due_on = serializers.DateField(allow_null=True)
    is_overdue = serializers.BooleanField()
    days_open = serializers.IntegerField()


class EnquirySummaryRowSerializer(serializers.Serializer):
    source = serializers.CharField()
    source_display = serializers.CharField()
    total = serializers.IntegerField()
    open = serializers.IntegerField()
    admitted = serializers.IntegerField()
    conversion_pct = serializers.FloatField()


class CallSummaryRowSerializer(serializers.Serializer):
    direction = serializers.CharField()
    direction_display = serializers.CharField()
    calls = serializers.IntegerField()
    total_minutes = serializers.IntegerField()
    average_minutes = serializers.FloatField()


class PostalRegisterRowSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    reference_no = serializers.CharField()
    direction = serializers.CharField()
    direction_display = serializers.CharField()
    from_title = serializers.CharField()
    to_title = serializers.CharField()
    posted_on = serializers.DateField()
    note = serializers.CharField()
    has_attachment = serializers.BooleanField()
