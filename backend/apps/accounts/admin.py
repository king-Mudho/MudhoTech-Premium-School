from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import PermissionGroup, PermissionModule, Role, RolePermission, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "email", "user_type", "is_active", "is_superuser")
    list_filter = ("user_type", "is_active", "is_superuser", "roles")
    search_fields = ("username", "email", "first_name", "last_name")
    ordering = ("username",)
    filter_horizontal = ("roles", "groups", "user_permissions")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal", {"fields": ("first_name", "last_name", "email", "phone")}),
        ("Type & roles", {"fields": ("user_type", "roles")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff_member", "is_superuser", "groups", "user_permissions")},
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
