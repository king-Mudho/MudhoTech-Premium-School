"""
Add the `certificates.signatory` permission module to an existing database.

New databases get it from `seed_foundation`. Here, rather than re-running the
seed (which would reset any role a school has customised), each role receives
exactly the rights it already has on `certificates.template`: the people who
design certificates are the ones who manage who signs them. Schools can change
that afterwards in role settings.
"""

from django.db import migrations


def add_module(apps, schema_editor):
    PermissionGroup = apps.get_model("accounts", "PermissionGroup")
    PermissionModule = apps.get_model("accounts", "PermissionModule")
    RolePermission = apps.get_model("accounts", "RolePermission")

    group = PermissionGroup.objects.filter(code="certificates").first()
    if group is None:
        return  # an unseeded database: seed_foundation will create everything
    module, created = PermissionModule.objects.get_or_create(
        code="certificates.signatory",
        defaults={"group": group, "name": "Signatories", "sequence": 40,
                  "supports_approve": False, "is_active": True},
    )
    if not created:
        return
    for grant in RolePermission.objects.filter(module__code="certificates.template"):
        RolePermission.objects.get_or_create(
            role_id=grant.role_id, module=module,
            defaults={"can_view": grant.can_view, "can_add": grant.can_add,
                      "can_change": grant.can_change, "can_delete": grant.can_delete,
                      "can_approve": False},
        )


def remove_module(apps, schema_editor):
    PermissionModule = apps.get_model("accounts", "PermissionModule")
    PermissionModule.objects.filter(code="certificates.signatory").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_login_and_audit_events"),
        ("certificates", "0005_signatory"),
    ]

    operations = [migrations.RunPython(add_module, remove_module)]
