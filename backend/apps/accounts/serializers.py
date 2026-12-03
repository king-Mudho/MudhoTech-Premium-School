from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import (
    AuditEvent,
    LoginEvent,
    PermissionGroup,
    PermissionModule,
    Role,
    RolePermission,
    User,
)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})


class RoleSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ("id", "code", "name", "is_superuser_role")


class CurrentUserSerializer(serializers.ModelSerializer):
    """
    The payload the frontend builds its navigation from.

    `permissions` is the resolved module->actions map. The frontend uses it to
    decide what to render; the backend re-checks every request regardless. The
    frontend is never a security boundary.
    """

    roles = RoleSummarySerializer(many=True, read_only=True)
    permissions = serializers.SerializerMethodField()
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "phone",
            "user_type",
            "is_superuser",
            "must_change_password",
            "roles",
            "permissions",
        )

    def get_permissions(self, obj) -> dict[str, list[str]]:
        return obj.get_permission_map()


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value, user=self.context["request"].user)
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    username_or_email = serializers.CharField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value)
        return value


# ------------------------------------------------------------ admin surfaces


class PermissionModuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissionModule
        fields = ("id", "code", "name", "description", "supports_approve", "is_active")


class PermissionGroupSerializer(serializers.ModelSerializer):
    modules = PermissionModuleSerializer(many=True, read_only=True)

    class Meta:
        model = PermissionGroup
        fields = ("id", "code", "name", "description", "sequence", "is_active", "modules")


class RolePermissionSerializer(serializers.ModelSerializer):
    module_code = serializers.CharField(source="module.code", read_only=True)

    class Meta:
        model = RolePermission
        fields = (
            "id",
            "module",
            "module_code",
            "can_view",
            "can_add",
            "can_change",
            "can_delete",
            "can_approve",
        )


class RoleSerializer(serializers.ModelSerializer):
    permissions = RolePermissionSerializer(many=True, read_only=True)

    class Meta:
        model = Role
        fields = (
            "id",
            "code",
            "name",
            "description",
            "is_system",
            "is_superuser_role",
            "is_active",
            "permissions",
        )
        read_only_fields = ("is_system",)


# ------------------------------------------------- module 28: administration


class UserAdminSerializer(serializers.ModelSerializer):
    """A user as an administrator sees them. Never carries the password hash."""

    roles = RoleSummarySerializer(many=True, read_only=True)
    role_names = serializers.SerializerMethodField()
    is_locked = serializers.BooleanField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    #: ★ An account with no role can sign in and do nothing — the state Teacher,
    #: Accountant and Librarian were all in, in the live MKS database.
    has_no_roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id", "username", "email", "first_name", "last_name", "full_name",
            "user_type", "is_active", "is_staff_member", "is_superuser",
            "is_locked", "has_no_roles", "roles", "role_names",
            "last_login", "last_login_ip", "failed_login_attempts",
            "must_change_password", "created_at",
        )
        read_only_fields = fields

    def get_role_names(self, obj) -> list:
        return sorted(role.name for role in obj.roles.all())

    def get_has_no_roles(self, obj) -> bool:
        return not obj.is_superuser and not obj.roles.exists()


class CreateUserSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    first_name = serializers.CharField(required=False, allow_blank=True, default="")
    last_name = serializers.CharField(required=False, allow_blank=True, default="")
    user_type = serializers.CharField(required=False, default="staff")
    roles = serializers.ListField(
        child=serializers.IntegerField(), required=False, default=list
    )
    #: Optional. Without one the account exists but cannot be signed into until a
    #: reset is issued — better than inventing a password and emailing it.
    password = serializers.CharField(
        required=False, allow_blank=True, write_only=True
    )


class SetRolesSerializer(serializers.Serializer):
    roles = serializers.ListField(child=serializers.IntegerField())


class ResetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)


class DeactivateSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class LoginEventSerializer(serializers.ModelSerializer):
    username_display = serializers.CharField(source="username", read_only=True)
    outcome_display = serializers.CharField(
        source="get_outcome_display", read_only=True
    )
    succeeded = serializers.BooleanField(read_only=True)

    class Meta:
        model = LoginEvent
        fields = (
            "id", "user", "username", "username_display", "outcome",
            "outcome_display", "succeeded", "ip_address", "user_agent",
            "occurred_at",
        )
        read_only_fields = fields


class AuditEventSerializer(serializers.ModelSerializer):
    action_display = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = AuditEvent
        fields = (
            "id", "action", "action_display", "actor", "actor_label",
            "target", "target_label", "summary", "ip_address", "occurred_at",
        )
        read_only_fields = fields


class FailedAttemptRowSerializer(serializers.Serializer):
    username = serializers.CharField()
    failures = serializers.IntegerField()
    last_at = serializers.DateTimeField()
    known_user = serializers.BooleanField()


class FailedAttemptsSerializer(serializers.Serializer):
    threshold = serializers.IntegerField()
    date_from = serializers.DateField(allow_null=True)
    date_to = serializers.DateField(allow_null=True)
    rows = FailedAttemptRowSerializer(many=True)
    total = serializers.IntegerField()


class AccountSummarySerializer(serializers.Serializer):
    total = serializers.IntegerField()
    active = serializers.IntegerField()
    inactive = serializers.IntegerField()
    locked = serializers.IntegerField()
    without_roles = serializers.IntegerField()
