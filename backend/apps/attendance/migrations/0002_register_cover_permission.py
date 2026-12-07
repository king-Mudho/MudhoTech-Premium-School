"""
BR-ATT-008: a teacher takes only their own classes' registers. Covering
another class needs `approve` on learner attendance, so the module now
supports it, and roles that already hold full rights on it (view, add,
change and delete) gain it. Teachers, who hold view/add/change only, stay
limited to their own classes.
"""

from django.db import migrations

MODULE = "attendance.learner"


def forwards(apps, schema_editor):
    PermissionModule = apps.get_model("accounts", "PermissionModule")
    RolePermission = apps.get_model("accounts", "RolePermission")
    PermissionModule.objects.filter(code=MODULE).update(supports_approve=True)
    RolePermission.objects.filter(
        module__code=MODULE, can_view=True, can_add=True, can_change=True, can_delete=True
    ).update(can_approve=True)


def backwards(apps, schema_editor):
    PermissionModule = apps.get_model("accounts", "PermissionModule")
    RolePermission = apps.get_model("accounts", "RolePermission")
    RolePermission.objects.filter(module__code=MODULE).update(can_approve=False)
    PermissionModule.objects.filter(code=MODULE).update(supports_approve=False)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_login_and_audit_events"),
        ("attendance", "0001_initial"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
