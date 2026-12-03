from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from .models import (
    Enrolment,
    Guardian,
    House,
    Learner,
    LearnerCategory,
    LearnerDocument,
    LearnerGuardian,
)


class PortalLoginSerializer(serializers.Serializer):
    temporary_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def validate_temporary_password(self, value):
        validate_password(value)
        return value


class LearnerCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = LearnerCategory
        fields = ("id", "name", "is_active")


class HouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = House
        fields = ("id", "name", "description", "is_active")


class GuardianSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    username = serializers.SerializerMethodField()
    learner_count = serializers.IntegerField(source="learners.count", read_only=True)

    class Meta:
        model = Guardian
        fields = (
            "id",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "email",
            "occupation",
            "address",
            "photo",
            "is_active",
            "username",
            "learner_count",
        )

    def get_username(self, obj) -> str | None:
        return obj.user.username if obj.user_id else None


class LearnerGuardianSerializer(serializers.ModelSerializer):
    guardian_name = serializers.CharField(source="guardian.full_name", read_only=True)
    guardian_phone = serializers.CharField(source="guardian.phone", read_only=True)
    guardian_username = serializers.SerializerMethodField()

    def get_guardian_username(self, obj) -> str | None:
        return obj.guardian.user.username if obj.guardian.user_id else None

    class Meta:
        model = LearnerGuardian
        fields = (
            "id",
            "learner",
            "guardian",
            "guardian_name",
            "guardian_phone",
            "guardian_username",
            "relationship",
            "is_primary",
        )


class EnrolmentSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(source="learner.admission_no", read_only=True)
    class_section_label = serializers.CharField(
        source="class_section.__str__", read_only=True
    )
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )

    class Meta:
        model = Enrolment
        fields = (
            "id",
            "learner",
            "learner_name",
            "admission_no",
            "academic_year",
            "academic_year_name",
            "class_section",
            "class_section_label",
            "roll_no",
            "enrolled_on",
            "is_active",
        )
        # DRF auto-generates UniqueTogetherValidators from the model constraints,
        # which would reject a duplicate enrolment with a generic 400 before the
        # service ever runs. Business rules live in the service (BR-LRN-011), so
        # it owns the check and returns a 409 that names the learner and year.
        # The database constraints remain the backstop.
        validators = []


class LearnerDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = LearnerDocument
        fields = ("id", "learner", "title", "file", "created_at")
        read_only_fields = ("created_at",)


class LearnerListSerializer(serializers.ModelSerializer):
    """Lean payload for the learner table."""

    full_name = serializers.CharField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    house_name = serializers.CharField(source="house.name", read_only=True)
    current_class = serializers.SerializerMethodField()

    class Meta:
        model = Learner
        fields = (
            "id",
            "admission_no",
            "first_name",
            "last_name",
            "full_name",
            "gender",
            "date_of_birth",
            "phone",
            "category_name",
            "house_name",
            "is_active",
            "current_class",
        )

    def get_current_class(self, obj) -> str | None:
        # Prefetched by the viewset (`_current_enrolments`) to avoid an N+1.
        enrolments = getattr(obj, "_current_enrolments", None)
        if enrolments:
            return str(enrolments[0].class_section)
        enrolment = getattr(obj, "_current_enrolment", None)
        return str(enrolment.class_section) if enrolment else None


class LearnerDateValidationMixin:
    def validate_date_of_birth(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value


class LearnerDetailSerializer(LearnerDateValidationMixin, serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    #: Null when the learner has no portal login — not every learner gets one.
    username = serializers.SerializerMethodField()
    guardian_links = LearnerGuardianSerializer(many=True, read_only=True)
    enrolments = EnrolmentSerializer(many=True, read_only=True)
    documents = LearnerDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = Learner
        fields = (
            "id",
            "admission_no",
            "first_name",
            "middle_name",
            "last_name",
            "full_name",
            "date_of_birth",
            "gender",
            "nationality",
            "country_of_birth",
            "place_of_birth",
            "home_language",
            "other_languages",
            "admitted_on",
            "category",
            "house",
            "photo",
            "phone",
            "email",
            "blood_group",
            "religion",
            "current_address",
            "permanent_address",
            "previous_school",
            "note",
            "is_active",
            "deactivated_on",
            "username",
            "guardian_links",
            "enrolments",
            "documents",
        )
        read_only_fields = ("deactivated_on",)

    def get_username(self, obj) -> str | None:
        return obj.user.username if obj.user_id else None


class LearnerCreateSerializer(LearnerDateValidationMixin, serializers.ModelSerializer):
    """
    BR-LRN-001: `admission_no` is optional — omit it and the sequence allocates
    one. Legacy required the user to type it and validated uniqueness only in
    the form, with no constraint behind it.
    """

    admission_no = serializers.CharField(required=False, allow_blank=True)
    create_login = serializers.BooleanField(default=True, write_only=True)
    date_of_birth = serializers.DateField(required=True, allow_null=False)
    nationality = serializers.CharField(required=True, allow_blank=False, max_length=100, trim_whitespace=True)

    class Meta:
        model = Learner
        fields = (
            "id",
            "admission_no",
            "first_name",
            "middle_name",
            "last_name",
            "date_of_birth",
            "gender",
            "nationality",
            "country_of_birth",
            "place_of_birth",
            "home_language",
            "other_languages",
            "admitted_on",
            "category",
            "house",
            "phone",
            "email",
            "blood_group",
            "religion",
            "current_address",
            "permanent_address",
            "previous_school",
            "note",
            "create_login",
        )


class PromotionSerializer(serializers.Serializer):
    """BR-LRN-013: promotion inserts next year's enrolment; it never edits this year's."""

    from_year = serializers.IntegerField()
    to_year = serializers.IntegerField()
    #: {from_class_section_id: to_class_section_id}
    mapping = serializers.DictField(child=serializers.IntegerField())
    learner_ids = serializers.ListField(
        child=serializers.IntegerField(), required=False, allow_null=True
    )

    def validate(self, attrs):
        if attrs["from_year"] == attrs["to_year"]:
            raise serializers.ValidationError(
                {"to_year": ["Source and target academic years must differ."]}
            )
        if not attrs["mapping"]:
            raise serializers.ValidationError(
                {"mapping": ["Provide at least one class-section mapping."]}
            )
        return attrs
