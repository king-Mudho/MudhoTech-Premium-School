"""Admission application API. Decisions are distinct from enrolments."""
from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.learners.models import (
    AdmissionApplication, AdmissionApplicationEvent, AdmissionConsent, AdmissionEmergencyContact, Learner,
)
from apps.learners.services import enrolment_service
from apps.learners.document_policy import configured_rules, requirements_for


class StaleApplication(APIException):
    status_code = 409
    default_code = "stale_application"
    default_detail = "This application changed. Close and reopen the editor to review the latest details before saving."


class EmergencyContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdmissionEmergencyContact
        fields = ("full_name", "relationship", "phone", "alternative_phone", "address", "priority", "authorised_to_collect")

    def validate_priority(self, value):
        if value < 1:
            raise serializers.ValidationError("Priority must be at least 1.")
        return value


class ConsentSerializer(serializers.ModelSerializer):
    class Meta:
        model = AdmissionConsent
        fields = ("id", "revision", "guardian", "kind", "granted", "version", "recorded_at")
        read_only_fields = ("id", "revision", "recorded_at")


class ConsentChangeSerializer(ConsentSerializer):
    expected_consent_id = serializers.IntegerField(required=True, allow_null=True, min_value=1, write_only=True)
    expected_consent_revision = serializers.IntegerField(required=True, allow_null=True, min_value=1, write_only=True)

    class Meta(ConsentSerializer.Meta):
        fields = (*ConsentSerializer.Meta.fields, "expected_consent_id", "expected_consent_revision")


class ApplicationSerializer(serializers.ModelSerializer):
    emergency_contacts = EmergencyContactSerializer(many=True, required=False)
    consents = ConsentSerializer(many=True, required=False)
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    academic_year_name = serializers.CharField(source="academic_year.name", read_only=True)
    term_name = serializers.CharField(source="term.name", read_only=True)
    class_section_label = serializers.StringRelatedField(source="class_section", read_only=True)
    events = serializers.SerializerMethodField()
    document_requirements = serializers.SerializerMethodField()
    expected_updated_at = serializers.DateTimeField(write_only=True, required=False)
    expected_revision = serializers.IntegerField(write_only=True, required=False, min_value=1)

    def get_document_requirements(self, obj) -> list[dict]:
        request = self.context.get("request")
        if not request or not request.user.has_module_action("learners.document", "view"):
            return []
        return requirements_for(obj)

    def get_events(self, obj) -> list[dict]:
        return [{"action": event.action, "note": event.note, "details": event.details, "actor": event.actor_id, "occurred_at": event.occurred_at} for event in obj.events.all()]

    class Meta:
        model = AdmissionApplication
        fields = ("id", "learner", "learner_name", "academic_year", "academic_year_name", "term", "term_name", "class_section", "class_section_label", "admission_type", "school_level", "boarding", "transport_required", "fee_responsible_guardian", "previous_school_name", "previous_grade", "transfer_reason", "academic_summary", "transport_requirements", "boarding_requirements", "remarks", "status", "decision_at", "decided_by", "rejection_reason", "enrolment", "created_at", "updated_at", "revision", "expected_updated_at", "expected_revision", "emergency_contacts", "consents", "events", "document_requirements")
        read_only_fields = ("status", "decision_at", "decided_by", "rejection_reason", "enrolment", "created_at", "updated_at", "revision")

    def validate(self, attrs):
        # Refuse writes before creating or changing a record when the school's
        # document policy cannot be interpreted safely.
        configured_rules()
        instance = self.instance
        if instance is None and "expected_updated_at" in attrs:
            raise serializers.ValidationError({"expected_updated_at": "A version may only be supplied when editing an application."})
        if instance is None and "expected_revision" in attrs:
            raise serializers.ValidationError({"expected_revision": "A revision may only be supplied when editing an application."})
        year = attrs.get("academic_year", getattr(instance, "academic_year", None))
        term = attrs.get("term", getattr(instance, "term", None))
        section = attrs.get("class_section", getattr(instance, "class_section", None))
        learner = attrs.get("learner", getattr(instance, "learner", None))
        if year and term and term.year_id != year.pk:
            raise serializers.ValidationError({"term": "The term must belong to the selected academic year."})
        if section and (not section.is_active or not section.class_level.is_active or not section.section.is_active):
            raise serializers.ValidationError({"class_section": "Select an active class and stream."})
        if learner and not learner.is_active:
            raise serializers.ValidationError({"learner": "The learner must be active."})
        fee_guardian = attrs.get("fee_responsible_guardian", getattr(instance, "fee_responsible_guardian", None))
        if fee_guardian and learner and (not fee_guardian.is_active or not learner.guardians.filter(pk=fee_guardian.pk).exists()):
            raise serializers.ValidationError({"fee_responsible_guardian": "Select an active guardian linked to this learner."})
        contacts = attrs.get("emergency_contacts")
        if contacts is not None:
            for contact in contacts:
                if any(not str(contact.get(field, "")).strip() for field in ("full_name", "relationship", "phone")):
                    raise serializers.ValidationError({"emergency_contacts": "Each contact needs a name, relationship and phone."})
        if contacts is not None and len({c.get("priority", 1) for c in contacts}) != len(contacts):
            raise serializers.ValidationError({"emergency_contacts": "Contact priorities must be unique."})
        consents = attrs.get("consents")
        if consents is not None:
            if any(not all(field in c for field in ("guardian", "kind", "granted", "version")) or not str(c.get("version", "")).strip() for c in consents):
                raise serializers.ValidationError({"consents": "Each consent needs a guardian, type, decision and document version."})
            if len({c["kind"] for c in consents}) != len(consents):
                raise serializers.ValidationError({"consents": "Record each consent type only once."})
            if learner and any(not learner.guardians.filter(pk=c["guardian"].pk).exists() for c in consents):
                raise serializers.ValidationError({"consents": "Each consenting guardian must be linked to this learner."})
        return attrs

    def _children(self, application, contacts, consents):
        actor = self.context["request"].user
        if contacts is not None:
            application.emergency_contacts.all().delete()
            for item in contacts:
                AdmissionEmergencyContact.objects.create(application=application, created_by=actor, updated_by=actor, **item)
        if consents is not None:
            application.consents.exclude(kind__in=[item["kind"] for item in consents]).delete()
            for item in consents:
                current = application.consents.filter(kind=item["kind"]).first()
                if current is None:
                    AdmissionConsent.objects.create(application=application, created_by=actor, updated_by=actor, **item)
                elif any(getattr(current, key) != value for key, value in item.items()):
                    for key, value in item.items():
                        setattr(current, key, value)
                    current.recorded_at = timezone.now()
                    current.revision += 1
                    current.updated_by = actor
                    current.save()

    @transaction.atomic
    def create(self, validated_data):
        contacts = validated_data.pop("emergency_contacts", [])
        consents = validated_data.pop("consents", [])
        actor = self.context["request"].user
        application = AdmissionApplication.objects.create(created_by=actor, updated_by=actor, **validated_data)
        self._children(application, contacts, consents)
        AdmissionApplicationEvent.objects.create(application=application, action="created", actor=actor)
        return application

    @transaction.atomic
    def update(self, instance, validated_data):
        instance = AdmissionApplication.objects.select_for_update().get(pk=instance.pk)
        if instance.status != AdmissionApplication.Status.DRAFT:
            raise serializers.ValidationError("Only a draft application can be changed.")
        if "expected_revision" not in validated_data:
            raise serializers.ValidationError({"expected_revision": "Reload the application and supply its current revision before saving changes."})
        if validated_data.pop("expected_revision") != instance.revision:
            raise StaleApplication()
        expected = validated_data.pop("expected_updated_at", None)
        if expected is not None and expected != instance.updated_at:
            raise StaleApplication()
        # Another editor may have changed the draft since initial validation.
        # Check the merged values again against the row held under lock.
        self.instance = instance
        self.validate(validated_data)
        # Changing the learner would invalidate the existing signed consent records.
        if "learner" in validated_data and validated_data["learner"].pk != instance.learner_id:
            raise serializers.ValidationError({"learner": "Create a new application for a different learner."})
        contacts = validated_data.pop("emergency_contacts", None)
        consents = validated_data.pop("consents", None)
        previous_consents = ([{"id": c.pk, "revision": c.revision, "guardian": c.guardian_id, "kind": c.kind, "granted": c.granted, "version": c.version, "recorded_at": c.recorded_at.isoformat()} for c in instance.consents.all()] if consents is not None else None)
        previous_contacts = list(instance.emergency_contacts.values("full_name", "relationship", "phone", "alternative_phone", "address", "priority", "authorised_to_collect")) if contacts is not None else None
        def json_value(value):
            return value.pk if hasattr(value, "pk") else value
        changes = {key: {"before": json_value(getattr(instance, key)), "after": json_value(value)} for key, value in validated_data.items() if json_value(getattr(instance, key)) != json_value(value)}
        changed = sorted([*validated_data.keys(), *(["emergency_contacts"] if contacts is not None else []), *(["consents"] if consents is not None else [])])
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.updated_by = self.context["request"].user
        instance.revision += 1
        instance.save()
        self._children(instance, contacts, consents)
        details = {"changes": changes}
        if previous_consents is not None:
            details["previous_consents"] = previous_consents
        if previous_contacts is not None:
            details["previous_contacts"] = previous_contacts
        AdmissionApplicationEvent.objects.create(application=instance, action="edited", note=", ".join(changed), details=details, actor=self.context["request"].user)
        return instance


def submission_errors(application, *, phase="submission", show_document_details=False):
    errors = {}
    learner = application.learner
    if not learner.is_active or not learner.date_of_birth or learner.date_of_birth > timezone.localdate() or not learner.nationality.strip():
        errors["learner"] = "An active learner with date of birth and nationality is required."
    primary = learner.guardian_links.filter(is_primary=True).select_related("guardian").first()
    if not primary or not primary.guardian.is_active or not primary.guardian.phone.strip() or not primary.guardian.address.strip():
        errors["guardian"] = "Link an active primary guardian with phone and residential address."
    if application.fee_responsible_guardian_id and not learner.guardian_links.filter(guardian_id=application.fee_responsible_guardian_id, guardian__is_active=True).exists():
        errors["fee_responsible_guardian"] = "The fee-responsible guardian must remain active and linked to this learner."
    if not application.emergency_contacts.exists():
        errors["emergency_contacts"] = "Add at least one emergency contact."
    valid_consents = set(application.consents.filter(granted=True, guardian__is_active=True, guardian__learner_links__learner=learner).values_list("kind", flat=True))
    if not {"enrolment", "rules", "privacy"}.issubset(valid_consents):
        errors["consents"] = "Record granted enrolment, school rules and privacy notice acknowledgements from a linked guardian."
    if application.admission_type == "transfer" and not application.previous_school_name.strip():
        errors["previous_school_name"] = "Previous school is required for a transfer."
    if application.term.year_id != application.academic_year_id:
        errors["term"] = "The term must belong to the selected academic year."
    if not application.class_section.is_active or not application.class_section.class_level.is_active or not application.class_section.section.is_active:
        errors["class_section"] = "The class and stream must be active."
    missing = [rule["label"] for rule in requirements_for(application) if not rule["met"] and (phase == "approval" or rule["required_at"] == "submission")]
    if missing:
        errors["documents"] = ("Required documents are missing or not verified: " + ", ".join(missing) + ".") if show_document_details else "Required admission documents are missing or need verification."
    return errors


class AdmissionApplicationViewSet(viewsets.ModelViewSet):
    queryset = AdmissionApplication.objects.select_related("learner", "academic_year", "term", "class_section__class_level", "class_section__section", "decided_by").prefetch_related("emergency_contacts", "consents", "events", "admission_documents")
    serializer_class = ApplicationSerializer
    permission_classes = [HasModulePermission]
    permission_module = "learners.enrolment"
    permission_action_map = {"submit": "change", "approve": "approve", "reject": "approve", "return_for_correction": "approve", "record_consent": "change"}
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ("status", "learner", "academic_year")

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        # Serializing document requirements can fail if private storage is
        # unavailable; do not commit a draft that the client sees as failed.
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        # Include response serialization in the same transaction as edits.
        return super().update(request, *args, **kwargs)

    @extend_schema(summary="Record one admission consent decision", request=ConsentChangeSerializer,
                   responses={200: ApplicationSerializer})
    @action(detail=True, methods=["post"], url_path="consents")
    def record_consent(self, request, pk=None):
        """Update one decision against the latest locked application state."""
        consent = ConsentChangeSerializer(data=request.data)
        consent.is_valid(raise_exception=True)
        decision = consent.validated_data
        with transaction.atomic():
            application = AdmissionApplication.objects.select_for_update().get(pk=self.get_object().pk)
            if application.status != AdmissionApplication.Status.DRAFT:
                return build_error("conflict", "Only a draft application can be changed.", status_code=409)
            existing = application.consents.filter(kind=decision["kind"]).first()
            if (decision["expected_consent_id"], decision["expected_consent_revision"]) != (
                (existing.pk, existing.revision) if existing else (None, None)
            ):
                raise StaleApplication()
            latest = [{"guardian": item.guardian_id, "kind": item.kind, "granted": item.granted, "version": item.version}
                      for item in application.consents.exclude(kind=decision["kind"])]
            latest.append({"guardian": decision["guardian"].pk, "kind": decision["kind"],
                           "granted": decision["granted"], "version": decision["version"]})
            serializer = self.get_serializer(application, data={"consents": latest, "expected_revision": application.revision}, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            response_data = serializer.data
        return Response(response_data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        with transaction.atomic():
            application = AdmissionApplication.objects.select_for_update().get(pk=self.get_object().pk)
            if application.status != AdmissionApplication.Status.DRAFT:
                return build_error("conflict", "Only a draft can be submitted.", status_code=409)
            errors = submission_errors(application, show_document_details=request.user.has_module_action("learners.document", "view"))
            if errors:
                return build_error("validation_error", "Complete the required admission information.", {key: [value] for key, value in errors.items()})
            application.status = AdmissionApplication.Status.REVIEW
            application.updated_by = request.user
            application.revision += 1
            application.save(update_fields=("status", "updated_by", "updated_at", "revision"))
            AdmissionApplicationEvent.objects.create(application=application, action="submitted", actor=request.user)
            response_data = self.get_serializer(application).data
        return Response(response_data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        try:
            with transaction.atomic():
                application = AdmissionApplication.objects.select_for_update().get(pk=self.get_object().pk)
                if application.status != AdmissionApplication.Status.REVIEW:
                    return build_error("conflict", "Only an application under review can be approved.", status_code=409)
                Learner.objects.select_for_update().get(pk=application.learner_id)
                errors = submission_errors(application, phase="approval", show_document_details=request.user.has_module_action("learners.document", "view"))
                if errors:
                    return build_error("validation_error", "Complete the required admission information.", {key: [value] for key, value in errors.items()})
                enrolment = enrolment_service.enrol(learner=application.learner, academic_year=application.academic_year, class_section=application.class_section, user=request.user)
                application.enrolment = enrolment
                application.status = AdmissionApplication.Status.APPROVED
                application.decided_by = request.user
                application.decision_at = timezone.now()
                application.updated_by = request.user
                application.revision += 1
                application.save(update_fields=("enrolment", "status", "decided_by", "decision_at", "updated_by", "updated_at", "revision"))
                AdmissionApplicationEvent.objects.create(application=application, action="approved", actor=request.user)
                response_data = self.get_serializer(application).data
        except enrolment_service.EnrolmentError as exc:
            return build_error("conflict", exc.message, status_code=409)
        except IntegrityError as exc:
            # Only the learner/year uniqueness constraint proves an enrolment
            # collision. Other integrity failures need normal error handling.
            constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
            if constraint == "uniq_enrolment_per_year":
                return build_error("conflict", "An enrolment already exists for this learner and year.", status_code=409)
            raise
        return Response(response_data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        reason = str(request.data.get("reason", "")).strip()
        if not reason or len(reason) > 2000:
            return build_error("validation_error", "Provide a rejection reason (up to 2000 characters).", {"reason": ["Required, up to 2000 characters."]})
        with transaction.atomic():
            application = AdmissionApplication.objects.select_for_update().get(pk=self.get_object().pk)
            if application.status != AdmissionApplication.Status.REVIEW:
                return build_error("conflict", "Only an application under review can be rejected.", status_code=409)
            application.status = AdmissionApplication.Status.REJECTED
            application.rejection_reason = reason
            application.decided_by = request.user
            application.decision_at = timezone.now()
            application.updated_by = request.user
            application.revision += 1
            application.save(update_fields=("status", "rejection_reason", "decided_by", "decision_at", "updated_by", "updated_at", "revision"))
            AdmissionApplicationEvent.objects.create(application=application, action="rejected", note=reason, actor=request.user)
            response_data = self.get_serializer(application).data
        return Response(response_data)

    @action(detail=True, methods=["post"], url_path="return-for-correction")
    def return_for_correction(self, request, pk=None):
        reason = str(request.data.get("reason", "")).strip()
        if not reason or len(reason) > 2000:
            return build_error("validation_error", "Provide a correction request (up to 2000 characters).")
        with transaction.atomic():
            application = AdmissionApplication.objects.select_for_update().get(pk=self.get_object().pk)
            if application.status != AdmissionApplication.Status.REVIEW:
                return build_error("conflict", "Only an application under review can be returned.", status_code=409)
            application.status = AdmissionApplication.Status.DRAFT
            application.updated_by = request.user
            application.revision += 1
            application.save(update_fields=("status", "updated_by", "updated_at", "revision"))
            AdmissionApplicationEvent.objects.create(application=application, action="returned", note=reason, actor=request.user)
            response_data = self.get_serializer(application).data
        return Response(response_data)
