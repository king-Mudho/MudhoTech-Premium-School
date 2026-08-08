from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import (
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

    def get_permissions(self, obj):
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
