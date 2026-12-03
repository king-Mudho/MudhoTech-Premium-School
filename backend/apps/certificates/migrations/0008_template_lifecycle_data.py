"""
Bring existing designs and roles into the review workflow (BR-CRT-020..023).

Designs that already exist were in use before review began, so they are marked
approved, with a history entry saying so, and keep issuing exactly as before.
Designs created from now on start as drafts.

Approving designs needs the `approve` right on `certificates.template` and
`certificates.id_card_template`, which until now did not offer it. Rather than
re-running the seed (which would reset customised roles), each role that holds
every other right on a design module (view, add, change, delete: what the seed
calls full access) also receives `approve`. Others keep exactly what they had.
"""

from django.db import migrations

MODULES = ("certificates.template", "certificates.id_card_template")


def forwards(apps, schema_editor):
    CertificateTemplate = apps.get_model("certificates", "CertificateTemplate")
    IdCardTemplate = apps.get_model("certificates", "IdCardTemplate")
    TemplateEvent = apps.get_model("certificates", "TemplateEvent")
    PermissionModule = apps.get_model("accounts", "PermissionModule")
    RolePermission = apps.get_model("accounts", "RolePermission")

    note = "This design was already in use when review was introduced."
    for template in CertificateTemplate.objects.all():
        template.status = "approved"
        template.save(update_fields=["status"])
        TemplateEvent.objects.create(certificate_template=template, action="upgraded",
                                     status="approved", note=note)
    for template in IdCardTemplate.objects.all():
        template.status = "approved"
        template.save(update_fields=["status"])
        TemplateEvent.objects.create(id_card_template=template, action="upgraded",
                                     status="approved", note=note)

    PermissionModule.objects.filter(code__in=MODULES).update(supports_approve=True)
    RolePermission.objects.filter(
        module__code__in=MODULES, can_view=True, can_add=True, can_change=True, can_delete=True,
    ).update(can_approve=True)


def backwards(apps, schema_editor):
    PermissionModule = apps.get_model("accounts", "PermissionModule")
    RolePermission = apps.get_model("accounts", "RolePermission")
    RolePermission.objects.filter(module__code__in=MODULES).update(can_approve=False)
    PermissionModule.objects.filter(code__in=MODULES).update(supports_approve=False)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_login_and_audit_events"),
        ("certificates", "0007_template_lifecycle"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
