"""
Functional parity — Discipline.

The defining defect is unusual: the controller is *correct*. It is the data
behind it that was never created — neither the permission codes it checks nor
the tables it queries.
"""

from datetime import date

import pytest
from django.db import connection
from django.urls import reverse

from apps.discipline.models import (
    Incident,
    IncidentAction,
    IncidentStatus,
    IncidentType,
    Severity,
)
from apps.discipline.services import discipline_service
from apps.discipline.services.discipline_service import DisciplineError

pytestmark = pytest.mark.django_db


# ------------------------------------------------- ★ the codes that existed


def test_parity_the_permission_codes_exist(cashier_client, admin_client):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    `admin/Discipline.php` is the **best-guarded controller in the codebase**: 12
    `hasPrivilege` calls across 14 methods, and unlike every other module here,
    **every one names its own code** — `incident` ×7, `incident_category` ×3,
    `incident_type` ×2.

    But those three codes **do not exist in `permission_category`**, so
    `hasPermission('incident-can_view')` can never match and all 12 correct
    checks deny everyone.

    Here the codes are seeded, so the checks mean something.
    """
    from apps.accounts.models import PermissionModule

    for code in (
        "discipline.incident",
        "discipline.incident_type",
        "discipline.report",
    ):
        assert PermissionModule.objects.filter(code=code).exists(), code

    assert cashier_client.get(reverse("v1:discipline:incident-list")).status_code == 403
    assert admin_client.get(reverse("v1:discipline:incident-list")).status_code == 200


def test_parity_access_does_not_depend_on_a_role_name(db, seeded, minor_incident):
    """
    ★ **Deprecate** MKS.

    `Rbac::hasPrivilege()` opens with

        if ($logged_user_role == 'Super Admin') {
            return true;
        }

    …a comparison on the role's **name**. With the incident codes missing, that
    short-circuit was the only way into the module — so renaming the Super Admin
    role would have made Discipline reachable by nobody at all.

    Here a role reaches the module because it holds the permission, whatever it
    is called.
    """
    from rest_framework.test import APIClient

    from apps.accounts.models import PermissionModule, Role, RolePermission, User

    role = Role.objects.create(code="deputy-head", name="Deputy Head")
    RolePermission.objects.create(
        role=role,
        module=PermissionModule.objects.get(code="discipline.incident"),
        can_view=True,
    )
    user = User.objects.create_user(username="dis-dep", password="x")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:discipline:incident-list")).status_code == 200


def test_parity_the_tables_exist():
    """
    ★ **Deprecate** MKS. `incident_reports`, `incident_types` and
    `incident_categories` are **absent from the database**, so even Super
    Admin's queries would have failed on the first join.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_name IN (
                'discipline_incident', 'discipline_incidenttype',
                'discipline_incidentcategory', 'discipline_incidentaction'
            )
            """
        )
        found = {row[0] for row in cursor.fetchall()}

    assert found == {
        "discipline_incident",
        "discipline_incidenttype",
        "discipline_incidentcategory",
        "discipline_incidentaction",
    }


def test_parity_the_type_register_is_gated_on_its_own_code(teacher_client):
    """
    **Deprecate** MKS. `edit_incident_type($id)` checks `incident can_edit` —
    not `incident_type can_edit`, which is what `incident_types()` and
    `delete_incident_type()` both use for the same resource.
    """
    assert teacher_client.get(reverse("v1:discipline:type-list")).status_code == 403


# --------------------------------------------------------- ★ the record


def test_parity_actions_are_not_overwritten(minor_incident, reporter, head):
    """
    ★ **Improve** MKS. `incident_reports.action_taken` was a single column that
    each edit overwrote, so an incident could show only its most recent
    handling.
    """
    discipline_service.add_action(
        incident=minor_incident, action="Verbal warning",
        taken_on=date(2026, 2, 10), taken_by=reporter,
    )
    discipline_service.add_action(
        incident=minor_incident, action="Guardian telephoned",
        taken_on=date(2026, 2, 11), taken_by=head,
    )

    assert IncidentAction.objects.filter(incident=minor_incident).count() == 2


def test_parity_an_incident_is_withdrawn_not_deleted(minor_incident):
    """
    ★ **Improve** MKS. `delete_incident_report($id)` removed the row — a
    behaviour record about a child, gone without trace.
    """
    discipline_service.withdraw_incident(
        incident=minor_incident, reason="Reported against the wrong learner."
    )
    minor_incident.refresh_from_db()

    assert minor_incident.status == IncidentStatus.WITHDRAWN
    assert minor_incident.withdrawn_reason
    assert Incident.objects.filter(pk=minor_incident.pk).exists()


def test_parity_an_incident_cannot_be_hard_deleted_through_the_api(
    admin_client, minor_incident
):
    r = admin_client.delete(
        reverse("v1:discipline:incident-detail", args=[minor_incident.pk])
    )
    assert r.status_code == 405
    assert Incident.objects.filter(pk=minor_incident.pk).exists()


def test_parity_a_deleted_incident_is_soft_deleted(minor_incident):
    minor_incident.delete()

    assert not Incident.objects.filter(pk=minor_incident.pk).exists()
    assert Incident.all_objects.filter(pk=minor_incident.pk).exists()


# ------------------------------------------------------------------- schema


def test_parity_severity_exists_and_is_a_choice():
    """
    ★ **Improve** MKS. There was **no severity column at all**, so a late
    arrival and a serious assault were the same kind of row and nothing could be
    triaged or escalated.
    """
    field = Incident._meta.get_field("severity")
    assert field.choices
    assert {c[0] for c in field.choices} == {
        Severity.MINOR,
        Severity.MODERATE,
        Severity.SERIOUS,
        Severity.CRITICAL,
    }


def test_parity_the_reporter_is_a_person(minor_incident, reporter):
    """
    **Deprecate** MKS. `reported_to` and `reported_by` were `trim|required`
    free-text form fields, not keys to staff.
    """
    assert minor_incident.reported_by_id == reporter.pk

    reporter.user.last_name = "Dube-Moyo"
    reporter.user.save(update_fields=["last_name"])
    minor_incident.refresh_from_db()
    assert minor_incident.reported_by.full_name == "Chipo Dube-Moyo"


def test_parity_the_class_is_one_key_not_two(minor_incident, grade4):
    """
    **Improve** MKS. `incident_reports` carried `class_id` and `section_id` as
    two loose columns; a class-section is one thing.
    """
    assert minor_incident.class_section_id == grade4.pk

    field_names = {f.name for f in Incident._meta.get_fields()}
    assert "class_id" not in field_names
    assert "section_id" not in field_names


def test_parity_status_is_derived_not_flagged(minor_incident):
    """`is_open` comes from the status; there is no second boolean to drift."""
    field_names = {f.name for f in Incident._meta.get_fields()}
    assert "is_open" not in field_names
    assert "is_resolved" not in field_names

    assert minor_incident.is_open
    discipline_service.resolve_incident(
        incident=minor_incident, outcome="Warned", resolved_on=date(2026, 2, 12)
    )
    minor_incident.refresh_from_db()
    assert not minor_incident.is_open


def test_parity_dates_are_dates():
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'discipline_%'
            AND column_name IN ('occurred_on', 'resolved_on', 'taken_on',
                                'guardian_informed_on', 'created_at')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        expected = "timestamp with time zone" if column == "created_at" else "date"
        assert data_type == expected, f"{table}.{column} is {data_type}"


def test_parity_there_is_one_incident_model():
    """
    **Deprecate** MKS. Two models covered the same three absent tables:
    `application/models/admin/Discipline_model.php` (182 lines, loaded by the
    controller) and `application/models/Incidentreport_model.php` (95 lines,
    used only by `admin/Bireports.php`).
    """
    import inspect

    from apps.discipline.services import discipline_service as service

    source = inspect.getsource(service)
    assert "Incident.objects" in source
    # One module, one set of queries — the BI reports will read this service.
    assert "IncidentReport" not in source
