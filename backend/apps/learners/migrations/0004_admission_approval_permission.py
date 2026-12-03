from django.db import migrations


def configure_admission_approval(apps, schema_editor):
    Module = apps.get_model("accounts", "PermissionModule")
    RolePermission = apps.get_model("accounts", "RolePermission")
    module = Module.objects.filter(code="learners.enrolment").first()
    if module:
        Module.objects.filter(pk=module.pk).update(supports_approve=True)
        # Only the existing administrator grant is extended. Other roles remain
        # unchanged and may be explicitly granted approval by the school.
        RolePermission.objects.filter(module=module, role__code="admin").update(can_approve=True)


class Migration(migrations.Migration):
    dependencies = [("learners", "0003_admissionapplication_admissionconsent_and_more"), ("accounts", "0001_initial")]
    operations = [migrations.RunPython(configure_admission_approval, migrations.RunPython.noop)]
