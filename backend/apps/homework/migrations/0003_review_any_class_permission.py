"""
BR-HW-007/008: a teacher sets, edits, marks and reviews homework only for a
class and subject they are allocated. Doing so for any class needs `approve`
on homework evaluation, which the module did not support, so not even an
administrator could review submissions. The module now supports it, and roles
that already hold full rights on it (view, add, change and delete) gain it.
"""

from django.db import migrations

MODULE = "homework.evaluation"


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
        ("homework", "0002_homeworksubmission"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
