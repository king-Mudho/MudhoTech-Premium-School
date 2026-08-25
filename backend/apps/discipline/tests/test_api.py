"""API tests — routes, permissions, the narrowing, exports."""

from datetime import date

import pytest
from django.urls import reverse

from apps.discipline.models import Incident
from apps.discipline.services import discipline_service

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------- the registers


def test_list_categories(admin_client, behaviour, lateness):
    r = admin_client.get(reverse("v1:discipline:category-list"))
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["name"] == "Behaviour")
    assert row["type_count"] == 1


def test_a_category_with_types_cannot_be_deleted(admin_client, behaviour, lateness):
    r = admin_client.delete(
        reverse("v1:discipline:category-detail", args=[behaviour.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "category_has_types"


def test_create_an_incident_type(admin_client, behaviour):
    r = admin_client.post(
        reverse("v1:discipline:type-list"),
        {
            "category": behaviour.pk,
            "name": "Damage to property",
            "default_severity": "moderate",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["label"] == "Behaviour — Damage to property"


def test_a_type_with_incidents_cannot_be_deleted(admin_client, lateness, minor_incident):
    r = admin_client.delete(reverse("v1:discipline:type-detail", args=[lateness.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "type_has_incidents"


# --------------------------------------------------------------- incidents


def test_log_an_incident(admin_client, tapiwa, tapiwa_enrolment, lateness, year, reporter):
    r = admin_client.post(
        reverse("v1:discipline:incident-list"),
        {
            "learner": tapiwa.pk,
            "incident_type": lateness.pk,
            "academic_year": year.pk,
            "description": "Arrived after the bell.",
            "occurred_on": "2026-02-10",
            "reported_by": reporter.pk,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["reference"].startswith("INC")
    assert r.data["severity"] == "minor", "defaulted from the type"
    assert r.data["is_open"] is True
    assert r.data["reported_by_name"] == "Chipo Dube"


def test_a_future_incident_is_a_conflict(admin_client, tapiwa, lateness, year):
    from django.utils import timezone
    from datetime import timedelta

    r = admin_client.post(
        reverse("v1:discipline:incident-list"),
        {
            "learner": tapiwa.pk,
            "incident_type": lateness.pk,
            "academic_year": year.pk,
            "description": "Not yet.",
            "occurred_on": str(timezone.localdate() + timedelta(days=1)),
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "occurred_in_the_future"


def test_add_an_action(admin_client, minor_incident, reporter):
    r = admin_client.post(
        reverse("v1:discipline:incident-add-action", args=[minor_incident.pk]),
        {
            "action": "Verbal warning given",
            "taken_on": "2026-02-10",
            "taken_by": reporter.pk,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["taken_by_name"] == "Chipo Dube"

    minor_incident.refresh_from_db()
    assert minor_incident.status == "in_progress"


def test_resolve_an_incident(admin_client, minor_incident):
    r = admin_client.post(
        reverse("v1:discipline:incident-resolve", args=[minor_incident.pk]),
        {"outcome": "Verbal warning.", "resolved_on": "2026-02-12"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["status"] == "resolved"
    assert r.data["resolved_on"] == "2026-02-12"
    assert r.data["is_open"] is False
    assert r.data["occurred_on"] == "2026-02-10", "the date is untouched"


def test_resolving_a_serious_one_without_an_outcome_is_a_conflict(
    admin_client, serious_incident
):
    r = admin_client.post(
        reverse("v1:discipline:incident-resolve", args=[serious_incident.pk]),
        {"outcome": ""},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "outcome_required"


def test_withdraw_an_incident(admin_client, minor_incident):
    r = admin_client.post(
        reverse("v1:discipline:incident-withdraw", args=[minor_incident.pk]),
        {"reason": "Wrong learner."},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["status"] == "withdrawn"
    assert r.data["withdrawn_reason"] == "Wrong learner."
    assert Incident.objects.filter(pk=minor_incident.pk).exists()


def test_record_the_guardian_was_informed(admin_client, minor_incident):
    r = admin_client.post(
        reverse("v1:discipline:incident-guardian-informed", args=[minor_incident.pk]),
        {"informed_on": "2026-02-11"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["guardian_informed_on"] == "2026-02-11"


def test_an_incident_cannot_be_deleted(admin_client, minor_incident):
    """A behaviour record is withdrawn, never destroyed."""
    r = admin_client.delete(
        reverse("v1:discipline:incident-detail", args=[minor_incident.pk])
    )
    assert r.status_code == 405


def test_incidents_filter_to_open(admin_client, minor_incident, serious_incident):
    r = admin_client.get(reverse("v1:discipline:incident-list"), {"open": "true"})
    assert r.data["count"] == 2

    discipline_service.resolve_incident(
        incident=minor_incident, outcome="Warned", resolved_on=date(2026, 2, 12)
    )
    r = admin_client.get(reverse("v1:discipline:incident-list"), {"open": "true"})
    assert r.data["count"] == 1
    r = admin_client.get(reverse("v1:discipline:incident-list"), {"open": "false"})
    assert r.data["count"] == 1


# ------------------------------------------------------------------ reports


def test_the_incident_log(admin_client, minor_incident, serious_incident):
    r = admin_client.get(reverse("v1:discipline:log"))
    assert r.status_code == 200
    assert r.data["total"] == 2
    assert r.data["rows"][0]["severity_display"] == "Serious"


def test_the_log_exports(admin_client, minor_incident):
    r = admin_client.get(reverse("v1:discipline:log"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    assert "ADM01001" in r.content.decode()


def test_follow_ups(admin_client, minor_incident, serious_incident):
    r = admin_client.get(reverse("v1:discipline:follow-ups"))
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["severity_display"] == "Serious"


def test_follow_ups_export(admin_client, serious_incident):
    r = admin_client.get(reverse("v1:discipline:follow-ups"), {"export": "csv"})
    assert r.status_code == 200
    assert serious_incident.reference in r.content.decode()


def test_the_learner_record_needs_a_learner(admin_client):
    r = admin_client.get(reverse("v1:discipline:record"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "learner_required"


def test_the_learner_record(admin_client, minor_incident, serious_incident, tapiwa):
    r = admin_client.get(reverse("v1:discipline:record"), {"learner": tapiwa.pk})
    assert r.status_code == 200
    assert len(r.data["rows"]) == 2


def test_the_type_summary(admin_client, minor_incident):
    r = admin_client.get(reverse("v1:discipline:summary"))
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["open"] == 1


def test_the_summary_exports(admin_client, minor_incident):
    r = admin_client.get(reverse("v1:discipline:summary"), {"export": "csv"})
    assert r.status_code == 200
    assert "TOTAL" in r.content.decode()


def test_a_bad_date_is_a_400(admin_client):
    r = admin_client.get(reverse("v1:discipline:log"), {"date_from": "not-a-date"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------- ★ the permissions


def test_a_teacher_can_log_but_not_close(
    teacher_client, tapiwa, tapiwa_enrolment, lateness, year, minor_incident
):
    """
    A teacher reports what they saw. Closing a behaviour record is not theirs —
    it is an `approve`, which the teacher's `view`+`add` grant excludes.
    """
    r = teacher_client.post(
        reverse("v1:discipline:incident-list"),
        {
            "learner": tapiwa.pk,
            "incident_type": lateness.pk,
            "academic_year": year.pk,
            "description": "Late again.",
        },
        format="json",
    )
    assert r.status_code == 201, r.data

    assert teacher_client.post(
        reverse("v1:discipline:incident-resolve", args=[minor_incident.pk]),
        {"outcome": "x"},
        format="json",
    ).status_code == 403
    assert teacher_client.post(
        reverse("v1:discipline:incident-withdraw", args=[minor_incident.pk]),
        {"reason": "x"},
        format="json",
    ).status_code == 403


def test_a_teacher_sees_only_their_own_classes(
    teacher_client, teacher_user, minor_incident, tapiwa_enrolment, rudo,
    rudo_enrolment, lateness, year, grade4,
):
    """★ `?mine=true` narrows the log — legacy's was Super-Admin-only and unnarrowed."""
    from apps.academics.models import ClassTeacher

    discipline_service.log_incident(
        learner=rudo, incident_type=lateness, academic_year=year,
        description="Late.",
    )
    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )

    r = teacher_client.get(reverse("v1:discipline:log"), {"mine": "true"})
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["admission_no"] == "ADM01001"

    # Unnarrowed, they see the school's log — the grant is `discipline.report`.
    assert teacher_client.get(reverse("v1:discipline:log")).data["total"] == 2


def test_a_teacher_cannot_manage_the_type_register(teacher_client, behaviour):
    assert teacher_client.get(reverse("v1:discipline:type-list")).status_code == 403
    assert teacher_client.post(
        reverse("v1:discipline:category-list"), {"name": "New"}, format="json"
    ).status_code == 403


def test_a_cashier_is_locked_out(cashier_client):
    """`HasModulePermission` fails closed — no discipline grant, no access."""
    assert cashier_client.get(reverse("v1:discipline:log")).status_code == 403
    assert cashier_client.get(reverse("v1:discipline:incident-list")).status_code == 403


def test_anonymous_is_rejected():
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:discipline:incident-list")).status_code in (401, 403)
    assert client.get(reverse("v1:discipline:log")).status_code in (401, 403)
