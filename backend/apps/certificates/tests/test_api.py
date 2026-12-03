"""API tests — routes, permissions, issuing as a POST, exports."""

from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.certificates.models import IssuedDocument
from apps.certificates.services import issuing_service

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- designs


def test_design_metadata_is_available_before_any_designs_exist(admin_client):
    certificates = admin_client.get(reverse("v1:certificates:design-metadata"))
    cards = admin_client.get(reverse("v1:certificates:id-card-design-metadata"))
    assert certificates.status_code == 200
    assert "admission_no" in certificates.data["learner"]
    assert "employee_id" in certificates.data["staff"]
    assert cards.status_code == 200
    assert "name" in cards.data and "blood_group" in cards.data


def test_list_certificate_designs(admin_client, transfer_template):
    r = admin_client.get(reverse("v1:certificates:design-list"))
    assert r.status_code == 200
    row = r.data["results"][0]
    assert row["name"] == "Transfer Certificate"
    assert "admission_no" in row["available_tokens"], "the designer can see them"


def test_create_a_design(admin_client):
    r = admin_client.post(
        reverse("v1:certificates:design-list"),
        {
            "name": "Merit Award",
            "audience": "learner",
            "body": "Awarded to [name] on [issued_on].",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["is_active"] is True


def test_an_unknown_placeholder_is_a_conflict(admin_client):
    """★ Legacy accepted any `[token]` and printed unknown ones literally."""
    r = admin_client.post(
        reverse("v1:certificates:design-list"),
        {"name": "Broken", "audience": "learner", "body": "Awarded to [nmae]."},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "unknown_tokens"


def test_a_design_with_issues_cannot_be_deleted(
    admin_client, transfer_template, issued_certificate
):
    r = admin_client.delete(
        reverse("v1:certificates:design-detail", args=[transfer_template.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "template_has_issues"


def test_create_an_id_card_design(admin_client):
    r = admin_client.post(
        reverse("v1:certificates:id-card-design-list"),
        {
            "name": "Staff Card",
            "audience": "staff",
            "title": "Staff Identity Card",
            "visible_fields": ["name", "employee_id", "designation"],
            "valid_months": 24,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["visible_fields"] == ["name", "employee_id", "designation"]
    assert "blood_group" in r.data["available_fields"]


def test_an_unknown_id_card_field_is_a_conflict(admin_client):
    r = admin_client.post(
        reverse("v1:certificates:id-card-design-list"),
        {"name": "Bad", "visible_fields": ["name", "shoe_size"]},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "unknown_fields"


# ----------------------------------------------------------- ★ issuing


def test_issue_a_certificate(admin_client, transfer_template, tapiwa, tapiwa_enrolment):
    """
    ★ Issuing is a **POST behind a permission**, and it records the issue.

    MKS's `generate($student, $class, $certificate)` was a `GET` that rendered a
    view from ids on the URL, with no check, recording nothing.
    """
    r = admin_client.post(
        reverse("v1:certificates:issued-certificate"),
        {
            "template": transfer_template.pk,
            "learner": tapiwa.pk,
            "issued_on": "2026-03-01",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["serial"].startswith("CERT")
    assert "Tapiwa Ncube" in r.data["rendered_body"]
    assert r.data["is_valid"] is True
    assert IssuedDocument.objects.count() == 1


def test_issuing_to_both_a_learner_and_staff_is_a_400(
    admin_client, transfer_template, tapiwa, teacher_profile
):
    r = admin_client.post(
        reverse("v1:certificates:issued-certificate"),
        {
            "template": transfer_template.pk,
            "learner": tapiwa.pk,
            "staff": teacher_profile.pk,
        },
        format="json",
    )
    assert r.status_code == 400


def test_issue_an_id_card(admin_client, learner_card, tapiwa):
    r = admin_client.post(
        reverse("v1:certificates:issued-id-card"),
        {"template": learner_card.pk, "learner": tapiwa.pk, "issued_on": "2026-01-15"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["serial"].startswith("IDC")
    assert r.data["valid_until"] == "2027-01-15"
    assert "Name: Tapiwa Ncube" in r.data["rendered_body"]
    assert "Admission number: ADM01101" in r.data["rendered_body"]
    assert r.data["rendered_design"]["header_colour"] == learner_card.header_colour
    assert r.data["rendered_design"]["template_name"] == learner_card.name
    issued = IssuedDocument.objects.get(pk=r.data["id"])
    tapiwa.first_name = "Changed"
    tapiwa.save(update_fields=["first_name"])
    learner_card.name = "Changed template name"
    learner_card.header_colour = "#ff0000"
    learner_card.save(update_fields=["name", "header_colour"])
    issued.refresh_from_db()
    assert "Name: Tapiwa Ncube" in issued.rendered_body
    assert issued.rendered_design == {"header_colour": "#595959", "template_name": "Learner ID Card"}


def test_id_card_rejects_recipient_of_wrong_audience(admin_client, learner_card, teacher_profile):
    r = admin_client.post(reverse("v1:certificates:issued-id-card"), {
        "template": learner_card.pk, "staff": teacher_profile.pk,
    }, format="json")
    assert r.status_code == 409
    assert r.data["error"]["code"] == "learner_required"
    assert not IssuedDocument.objects.exists()


def test_issue_a_batch(admin_client, transfer_template, tapiwa, rudo):
    r = admin_client.post(
        reverse("v1:certificates:issued-batch"),
        {"template": transfer_template.pk, "learners": [tapiwa.pk, rudo.pk]},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["issued"] == 2
    assert len(r.data["serials"]) == 2


def test_preview_does_not_issue(admin_client, transfer_template, tapiwa):
    r = admin_client.post(
        reverse("v1:certificates:issued-preview"),
        {"template": transfer_template.pk, "learner": tapiwa.pk},
        format="json",
    )
    assert r.status_code == 200
    assert "Tapiwa Ncube" in r.data["body"]
    assert IssuedDocument.objects.count() == 0, "a preview issues nothing"


def test_revoke_a_document(admin_client, issued_certificate):
    r = admin_client.post(
        reverse("v1:certificates:issued-revoke", args=[issued_certificate.pk]),
        {"reason": "Issued in error.", "revoked_on": "2026-03-05"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["revoked_on"] == "2026-03-05"
    assert r.data["is_valid"] is False
    assert IssuedDocument.objects.filter(pk=issued_certificate.pk).exists()


def test_an_issued_document_cannot_be_edited(admin_client, issued_certificate):
    """The record of what was handed over is not editable."""
    r = admin_client.put(
        reverse("v1:certificates:issued-detail", args=[issued_certificate.pk]),
        {"rendered_body": "Something else"},
        format="json",
    )
    assert r.status_code == 405


def test_an_issued_document_cannot_be_deleted(admin_client, issued_certificate):
    r = admin_client.delete(
        reverse("v1:certificates:issued-detail", args=[issued_certificate.pk])
    )
    assert r.status_code == 405


# ------------------------------------------------------------------ reports


def test_the_issue_register(admin_client, issued_certificate, issued_card):
    r = admin_client.get(reverse("v1:certificates:register"))
    assert r.status_code == 200
    assert r.data["total"] == 2


def test_the_register_exports(admin_client, issued_certificate):
    r = admin_client.get(reverse("v1:certificates:register"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    assert issued_certificate.serial in r.content.decode()


def test_the_register_filters_by_kind(admin_client, issued_certificate, issued_card):
    r = admin_client.get(reverse("v1:certificates:register"), {"kind": "id_card"})
    assert r.data["total"] == 1
    assert r.data["rows"][0]["serial"] == issued_card.serial


def test_expiring_cards(admin_client, learner_card, tapiwa):
    issuing_service.issue_id_card(
        template=learner_card,
        learner=tapiwa,
        issued_on=timezone.localdate() - timedelta(days=355),
    )
    r = admin_client.get(reverse("v1:certificates:expiring"))
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["days_left"] == 10


def test_expiring_cards_export(admin_client, learner_card, tapiwa):
    issuing_service.issue_id_card(
        template=learner_card,
        learner=tapiwa,
        issued_on=timezone.localdate() - timedelta(days=355),
    )
    r = admin_client.get(reverse("v1:certificates:expiring"), {"export": "csv"})
    assert r.status_code == 200
    assert "Days left" in r.content.decode()


def test_a_bad_within_days_is_a_400(admin_client):
    r = admin_client.get(
        reverse("v1:certificates:expiring"), {"within_days": "soon"}
    )
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_within_days"


def test_learner_documents_needs_a_learner(admin_client):
    r = admin_client.get(reverse("v1:certificates:learner"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "learner_required"


def test_learner_documents(admin_client, issued_certificate, issued_card, tapiwa):
    r = admin_client.get(reverse("v1:certificates:learner"), {"learner": tapiwa.pk})
    assert r.status_code == 200
    assert len(r.data["rows"]) == 2


def test_a_bad_date_is_a_400(admin_client):
    r = admin_client.get(
        reverse("v1:certificates:register"), {"date_from": "not-a-date"}
    )
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------- ★ the permissions


def test_generating_a_document_needs_a_permission(
    teacher_client, transfer_template, tapiwa
):
    """
    ★ **The defect this module exists to fix.**

    `Generatecertificate` had **one check across six methods** and
    `Generateidcard` one across five. `generate()`, `generatemultiple()` and
    `generatemultipledd()` all ran ungated, taking the learner id off the URL.
    """
    assert teacher_client.post(
        reverse("v1:certificates:issued-certificate"),
        {"template": transfer_template.pk, "learner": tapiwa.pk},
        format="json",
    ).status_code == 403
    assert teacher_client.post(
        reverse("v1:certificates:issued-batch"),
        {"template": transfer_template.pk, "learners": [tapiwa.pk]},
        format="json",
    ).status_code == 403
    assert IssuedDocument.objects.count() == 0


def test_designing_needs_a_permission(teacher_client):
    """
    ★ MKS gated designing on `design_certificate` — whose two checks were
    **commented out**, so those paths ran with no gate at all.
    """
    assert teacher_client.get(
        reverse("v1:certificates:design-list")
    ).status_code == 403
    assert teacher_client.post(
        reverse("v1:certificates:design-list"),
        {"name": "x", "body": "y"},
        format="json",
    ).status_code == 403


def test_revoking_needs_approve_not_merely_change(db, seeded, issued_certificate):
    """Revoking withdraws a document the school has already handed over."""
    from rest_framework.test import APIClient

    from apps.accounts.models import PermissionModule, Role, RolePermission, User

    role = Role.objects.create(code="registrar-clerk", name="Registrar Clerk")
    RolePermission.objects.create(
        role=role,
        module=PermissionModule.objects.get(code="certificates.issue"),
        can_view=True,
        can_add=True,
        can_change=True,
        can_approve=False,
    )
    user = User.objects.create_user(username="crt-clk", password="x")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:certificates:issued-list")).status_code == 200
    r = client.post(
        reverse("v1:certificates:issued-revoke", args=[issued_certificate.pk]),
        {"reason": "x"},
        format="json",
    )
    assert r.status_code == 403


def test_a_cashier_is_locked_out(cashier_client):
    """`HasModulePermission` fails closed — no certificates grant, no access."""
    assert cashier_client.get(reverse("v1:certificates:register")).status_code == 403
    assert cashier_client.get(reverse("v1:certificates:issued-list")).status_code == 403


def test_anonymous_is_rejected():
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:certificates:design-list")).status_code in (401, 403)
    assert client.post(
        reverse("v1:certificates:issued-certificate"), {}, format="json"
    ).status_code in (401, 403)
