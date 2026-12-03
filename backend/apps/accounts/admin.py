from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.db.models import Q

from .models import PermissionGroup, PermissionModule, Role, RolePermission, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "user_type", "is_active", "is_superuser")
    list_filter = ("user_type", "is_active", "is_superuser", "roles")
    search_fields = ("username", "email", "first_name", "last_name")
    ordering = ("username",)
    filter_horizontal = ("roles", "groups", "user_permissions")
    readonly_fields = ("receipt_history_notice",)
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal", {"fields": ("first_name", "last_name", "email", "phone")}),
        ("Type & roles", {"fields": ("user_type", "roles")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff_member", "is_superuser", "groups", "user_permissions", "receipt_history_notice")},
        ),
        ("Security", {"fields": ("failed_login_attempts", "locked_until", "must_change_password")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("username", "email", "user_type", "password1", "password2"),
            },
        ),
    )

    def _has_receipt_history(self, obj):
        if obj is None or obj.pk is None:
            return False
        from apps.billing.models import Payment

        return Payment.all_objects.filter(
            Q(created_by_id=obj.pk) | Q(received_by_id=obj.pk) | Q(deleted_by_id=obj.pk)
        ).exists()

    @admin.display(description="Receipt history")
    def receipt_history_notice(self, obj):
        if self._has_receipt_history(obj):
            return "This account is referenced by receipt history. Deactivate it instead of deleting it."
        return "No receipt history references this account."

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and not self._has_receipt_history(obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        # Bulk deletion skips per-object permission checks. Require individual
        # review so linked receipt history cannot be deleted by this route.
        actions.pop("delete_selected", None)
        return actions


class RolePermissionInline(admin.TabularInline):
    model = RolePermission
    extra = 0


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_system", "is_superuser_role", "is_active")
    inlines = [RolePermissionInline]


class PermissionModuleInline(admin.TabularInline):
    model = PermissionModule
    extra = 0


@admin.register(PermissionGroup)
class PermissionGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "sequence", "is_active")
    inlines = [PermissionModuleInline]
