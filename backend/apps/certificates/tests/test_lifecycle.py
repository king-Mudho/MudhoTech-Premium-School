"""
Reviewing designs before they issue anything (BR-CRT-020 … BR-CRT-023).
"""

from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import PermissionModule, Role, RolePermission, User
from apps.certificates.models import CertificateTemplate, IdCardTemplate, IssuedDocument, TemplateEvent
from apps.certificates.services import issuing_service, template_lifecycle
from apps.certificates.services.issuing_service import CertificateError

DESIGNS = "/api/v1/certificates/designs/"


def _user(username, role="admin"):
    user = User.objects.create_user(username=username, password="x")
    user.roles.add(Role.objects.get(code=role))
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def writer(db, seeded):
    return _user("crt-writer")


@pytest.fixture
def reviewer(db, seeded):
    return _user("crt-reviewer")


@pytest.fixture
def draft(writer):
    return issuing_service.save_certificate_template(
        name="Merit", audience="learner", design="merit", body="for effort in [class].",
        created_by=writer, updated_by=writer,
    )


def _actions(template):
    return [e.action for e in template_lifecycle.history(template)]


# ------------------------------------------------------------ BR-CRT-020


def test_a_new_design_is_a_draft_and_cannot_issue(draft, tapiwa, tapiwa_enrolment):
    assert draft.status == "draft" and draft.is_active
    assert _actions(draft) == ["created"]
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=draft, learner=tapiwa)
    assert exc.value.code == "template_not_approved"
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_batch(template=draft, learners=[tapiwa], kind="certificate")
    assert exc.value.code == "template_not_approved"
    assert not IssuedDocument.objects.exists()


def test_a_card_design_also_needs_approval(writer, tapiwa):
    card = issuing_service.save_id_card_template(name="Card", audience="learner", title="Student card",
                                                 visible_fields=["name"], created_by=writer)
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_id_card(template=card, learner=tapiwa)
    assert exc.value.code == "template_not_approved"


def test_the_full_review_path_then_issues(draft, writer, reviewer, tapiwa, tapiwa_enrolment):
    template_lifecycle.submit(draft, user=writer, note="Ready")
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=draft, learner=tapiwa)
    assert exc.value.code == "template_not_approved", "in review is not approved"

    approved = template_lifecycle.approve(draft, user=reviewer, note="Looks right")
    assert approved.status == "approved"
    doc = issuing_service.issue_certificate(template=approved, learner=tapiwa, issued_on=date(2026, 3, 1))
    assert doc.serial
    events = list(template_lifecycle.history(draft))
    assert [e.action for e in events] == ["created", "submitted", "approved"]
    assert events[-1].actor == reviewer and events[-1].note == "Looks right"


# ------------------------------------------------------------ BR-CRT-021


def test_nobody_approves_a_version_they_wrote_or_submitted(draft, writer, reviewer, db, seeded):
    template_lifecycle.submit(draft, user=writer)
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.approve(draft, user=writer)
    assert exc.value.code == "own_design"

    # Someone else who edited it is an author too, even if a third person submits.
    template_lifecycle.withdraw(draft, user=writer)
    issuing_service.save_certificate_template(template=CertificateTemplate.objects.get(pk=draft.pk),
                                              body="for real effort in [class].", updated_by=reviewer)
    third = _user("crt-third")
    template_lifecycle.submit(draft, user=third)
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.approve(draft, user=reviewer)
    assert exc.value.code == "own_design"
    with pytest.raises(CertificateError):
        template_lifecycle.approve(draft, user=writer)  # wrote the original, never approved since
    fourth = _user("crt-fourth")
    assert template_lifecycle.approve(draft, user=fourth).status == "approved"


def test_returning_needs_a_reason_and_goes_back_to_draft(draft, writer, reviewer):
    template_lifecycle.submit(draft, user=writer)
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.return_for_changes(draft, user=reviewer, note="  ")
    assert exc.value.code == "note_required"
    returned = template_lifecycle.return_for_changes(draft, user=reviewer, note="Spell the title out")
    assert returned.status == "draft"
    assert template_lifecycle.history(draft).last().note == "Spell the title out"


def test_steps_only_happen_from_the_right_status(draft, writer, reviewer):
    for step in ("withdraw", "return_for_changes"):
        with pytest.raises(CertificateError) as exc:
            getattr(template_lifecycle, step)(draft, user=reviewer, note="x")
        assert exc.value.code == "wrong_status"
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.approve(draft, user=reviewer)
    assert exc.value.code == "wrong_status", "a draft must be submitted first"
    template_lifecycle.submit(draft, user=writer)
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.submit(draft, user=writer)
    assert exc.value.code == "wrong_status"


def test_an_empty_plain_design_cannot_be_submitted(writer):
    empty = issuing_service.save_certificate_template(name="Empty", audience="learner", body="  ",
                                                      created_by=writer)
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.submit(empty, user=writer)
    assert exc.value.code == "empty_template"


# ------------------------------------------------------------ BR-CRT-022


def test_changing_what_prints_sends_an_approved_design_back_to_draft(draft, writer, reviewer):
    template_lifecycle.submit(draft, user=writer)
    template_lifecycle.approve(draft, user=reviewer)
    template = CertificateTemplate.objects.get(pk=draft.pk)

    renamed = issuing_service.save_certificate_template(template=template, name="Merit award", updated_by=writer)
    assert renamed.status == "approved", "a rename does not print"

    reworded = issuing_service.save_certificate_template(template=renamed, design_title="Award of Merit",
                                                         updated_by=writer)
    assert reworded.status == "draft"
    last = template_lifecycle.history(draft).last()
    assert last.action == "changed" and last.fields == ["design_title"] and last.actor == writer

    same = issuing_service.save_certificate_template(template=reworded, design_title="Award of Merit",
                                                     updated_by=writer)
    assert template_lifecycle.history(same).last().pk == last.pk, "saving the same values records nothing"


def test_a_design_under_review_returns_to_draft_when_edited(draft, writer):
    template_lifecycle.submit(draft, user=writer)
    after = issuing_service.save_certificate_template(template=CertificateTemplate.objects.get(pk=draft.pk),
                                                      body="for effort.", updated_by=writer)
    assert after.status == "draft"


def test_status_cannot_be_set_through_the_save_service_or_api(draft, writer):
    t = issuing_service.save_certificate_template(template=draft, status="approved", is_active=False,
                                                  updated_by=writer)
    assert t.status == "draft" and t.is_active

    client = _client(writer)
    r = client.patch(f"{DESIGNS}{draft.pk}/", {"status": "approved", "is_active": False}, format="json")
    assert r.status_code == 200
    assert r.data["status"] == "draft" and r.data["is_active"] is True


# ------------------------------------------------------------ BR-CRT-023


def test_retiring_stops_issuing_but_keeps_issued_documents(draft, writer, reviewer, tapiwa, tapiwa_enrolment):
    template_lifecycle.submit(draft, user=writer)
    approved = template_lifecycle.approve(draft, user=reviewer)
    doc = issuing_service.issue_certificate(template=approved, learner=tapiwa, issued_on=date(2026, 3, 1))

    retired = template_lifecycle.retire(approved, user=writer, note="Replaced for 2027")
    assert not retired.is_active and retired.status == "approved"
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=retired, learner=tapiwa)
    assert exc.value.code == "template_inactive"
    doc.refresh_from_db()
    assert doc.revoked_on is None and doc.rendered_svg, "issued documents are untouched"

    with pytest.raises(CertificateError) as exc:
        template_lifecycle.submit(retired, user=writer)
    assert exc.value.code == "wrong_status", "an approved design is not resubmitted"

    back = template_lifecycle.reinstate(retired, user=writer)
    assert back.is_active and back.status == "approved"
    assert issuing_service.issue_certificate(template=back, learner=tapiwa, issued_on=date(2026, 3, 2))
    assert _actions(draft)[-2:] == ["retired", "reinstated"]


def test_a_design_in_review_cannot_be_retired(draft, writer):
    template_lifecycle.submit(draft, user=writer)
    with pytest.raises(CertificateError) as exc:
        template_lifecycle.retire(draft, user=writer)
    assert exc.value.code == "in_review"


# ------------------------------------------------------------ API and permissions


def test_the_review_api(writer, reviewer):
    w, r = _client(writer), _client(reviewer)
    created = w.post(DESIGNS, {"name": "Sports", "audience": "learner", "body": "for sport in [class].",
                               "design": "sports"}, format="json")
    assert created.status_code == 201, created.data
    assert created.data["status"] == "draft"
    pk = created.data["id"]

    assert w.post(f"{DESIGNS}{pk}/submit/", {"note": "Please check"}, format="json").data["status"] == "in_review"
    own = w.post(f"{DESIGNS}{pk}/approve/", {}, format="json")
    assert own.status_code == 409 and own.data["error"]["code"] == "own_design"
    ok = r.post(f"{DESIGNS}{pk}/approve/", {"note": "Fine"}, format="json")
    assert ok.status_code == 200 and ok.data["status"] == "approved"
    assert ok.data["last_event"]["action"] == "approved"
    assert ok.data["last_event"]["actor_name"]

    history = r.get(f"{DESIGNS}{pk}/history/").data
    assert [e["action"] for e in history] == ["created", "submitted", "approved"]
    assert history[1]["note"] == "Please check"

    assert r.post(f"{DESIGNS}{pk}/retire/", {}, format="json").data["is_active"] is False
    assert r.post(f"{DESIGNS}{pk}/reinstate/", {}, format="json").data["is_active"] is True
    listed = r.get(DESIGNS, {"status": "approved"}).data["results"]
    assert pk in [d["id"] for d in listed]


def test_approving_needs_the_approve_right(writer, draft):
    role = Role.objects.create(code="designer", name="Designer")
    RolePermission.objects.create(
        role=role, module=PermissionModule.objects.get(code="certificates.template"),
        can_view=True, can_add=True, can_change=True, can_delete=False, can_approve=False,
    )
    designer = User.objects.create_user(username="crt-designer", password="x")
    designer.roles.add(role)
    client = _client(designer)

    template_lifecycle.submit(draft, user=writer)
    assert client.post(f"{DESIGNS}{draft.pk}/approve/", {}, format="json").status_code == 403
    assert client.post(f"{DESIGNS}{draft.pk}/return/", {"note": "x"}, format="json").status_code == 403
    assert client.post(f"{DESIGNS}{draft.pk}/withdraw/", {}, format="json").status_code == 200
    assert client.get(f"{DESIGNS}{draft.pk}/history/").status_code == 200


def test_the_seed_offers_approve_on_design_modules(db, seeded):
    for code in ("certificates.template", "certificates.id_card_template"):
        assert PermissionModule.objects.get(code=code).supports_approve
        assert RolePermission.objects.get(role__code="admin", module__code=code).can_approve


def test_the_upgrade_marks_existing_designs_approved(db, seeded):
    """Designs in use before review began keep issuing (migration 0008)."""
    from importlib import import_module

    from django.apps import apps

    old = CertificateTemplate.objects.create(name="Old", audience="learner", body="Old wording.")
    card = IdCardTemplate.objects.create(name="Old card", audience="learner", title="Card")
    assert old.status == card.status == "draft"
    import_module("apps.certificates.migrations.0008_template_lifecycle_data").forwards(apps, None)
    for template in (old, card):
        template.refresh_from_db()
        assert template.status == "approved"
        assert [e.action for e in template.events.all()] == ["upgraded"]


def test_events_belong_to_exactly_one_design(draft):
    from django.db import IntegrityError, transaction

    card = IdCardTemplate.objects.create(name="Card", audience="learner", title="Card")
    with pytest.raises(IntegrityError), transaction.atomic():
        TemplateEvent.objects.create(certificate_template=draft, id_card_template=card,
                                     action="created", status="draft")
