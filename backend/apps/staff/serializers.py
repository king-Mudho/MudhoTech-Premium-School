from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.serializers import RoleSummarySerializer

from .models import Department, Designation, StaffDocument, StaffProfile


class DepartmentSerializer(serializers.ModelSerializer):
    staff_count = serializers.IntegerField(source="staff.count", read_only=True)

    class Meta:
        model = Department
        fields = ("id", "name", "description", "is_active", "staff_count")


class DesignationSerializer(serializers.ModelSerializer):
    staff_count = serializers.IntegerField(source="staff.count", read_only=True)

    class Meta:
        model = Designation
        fields = ("id", "name", "description", "is_active", "staff_count")


class StaffDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffDocument
        fields = ("id", "staff", "document_type", "title", "file", "created_at")
        read_only_fields = ("created_at",)


class StaffListSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    #: The linked login account. Subject allocations and class-teacher
    #: assignments reference the *user*, not the staff profile, so the frontend
    #: needs this to populate a teacher picker. Null when the profile has no
    #: login (a staff record can exist before an account is provisioned).
    user = serializers.IntegerField(source="user_id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    designation_name = serializers.CharField(source="designation.name", read_only=True)
    role_names = serializers.SerializerMethodField()

    class Meta:
        model = StaffProfile
        fields = (
            "id",
            "employee_id",
            "full_name",
            "user",
            "username",
            "email",
            "contact_no",
            "department_name",
            "designation_name",
            "role_names",
            "contract_type",
            "is_active",
        )

    def get_role_names(self, obj) -> list[str]:
        return [role.name for role in obj.user.roles.all()] if obj.user_id else []


class StaffDetailSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    designation_name = serializers.CharField(source="designation.name", read_only=True)
    roles = serializers.SerializerMethodField()
    documents = StaffDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = StaffProfile
        fields = (
            "id",
            "employee_id",
            "full_name",
            "first_name",
            "last_name",
            "username",
            "email",
            "department",
            "department_name",
            "designation",
            "designation_name",
            "date_of_birth",
            "gender",
            "marital_status",
            "qualification",
            "work_experience",
            "contact_no",
            "emergency_contact_no",
            "local_address",
            "permanent_address",
            "joined_on",
            "left_on",
            "contract_type",
            "photo",
            "note",
            "is_active",
            "roles",
            "documents",
        )
        # BR-STF-006: `is_active` changes only through set-active, which also
        # switches the login; an edit would leave the two out of step.
        read_only_fields = ("employee_id", "left_on", "is_active")

    @extend_schema_field(RoleSummarySerializer(many=True))
    def get_roles(self, obj):
        if not obj.user_id:
            return []
        return RoleSummarySerializer(obj.user.roles.all(), many=True).data


class StaffCreateSerializer(serializers.Serializer):
    """
    Onboarding takes the person AND their account, because a staff member
    without a login cannot do anything in this system.
    """

    first_name = serializers.CharField()
    last_name = serializers.CharField()
    email = serializers.EmailField(required=False, allow_blank=True)
    employee_id = serializers.CharField(required=False, allow_blank=True)
    username = serializers.CharField(required=False, allow_blank=True)
    role_codes = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )

    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), required=False, allow_null=True
    )
    designation = serializers.PrimaryKeyRelatedField(
        queryset=Designation.objects.all(), required=False, allow_null=True
    )
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    gender = serializers.CharField(required=False, allow_blank=True)
    marital_status = serializers.CharField(required=False)
    qualification = serializers.CharField(required=False, allow_blank=True)
    work_experience = serializers.CharField(required=False, allow_blank=True)
    contact_no = serializers.CharField(required=False, allow_blank=True)
    emergency_contact_no = serializers.CharField(required=False, allow_blank=True)
    local_address = serializers.CharField(required=False, allow_blank=True)
    permanent_address = serializers.CharField(required=False, allow_blank=True)
    joined_on = serializers.DateField(required=False)
    contract_type = serializers.CharField(required=False)
    note = serializers.CharField(required=False, allow_blank=True)


class SetActiveSerializer(serializers.Serializer):
    is_active = serializers.BooleanField()
    left_on = serializers.DateField(required=False, allow_null=True)


class AssignRolesSerializer(serializers.Serializer):
    """BR-STF-004 — a staff member may hold several roles."""

    role_codes = serializers.ListField(child=serializers.CharField())
