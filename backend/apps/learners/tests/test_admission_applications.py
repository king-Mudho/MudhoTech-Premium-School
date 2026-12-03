from datetime import date
import json

import pytest
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.learners.models import Enrolment, LearnerGuardian
from apps.schoolsettings.models import AcademicTerm

pytestmark = pytest.mark.django_db


@pytest.fixture
def application_data(year, grade4, learner, guardian):
    learner.nationality = "Zimbabwean"
    learner.save(update_fields=["nationality"])
    guardian.address = "Synthetic address"
    guardian.save(update_fields=["address"])
    LearnerGuardian.objects.create(learner=learner, guardian=guardian, is_primary=True)
    term = AcademicTerm.objects.create(year=year, name="Term 1", sequence=1, start_date=date(2026, 1, 6), end_date=date(2026, 4, 1))
    return {
        "learner": learner.pk, "academic_year": year.pk, "term": term.pk,
        "class_section": grade4.pk, "admission_type": "new", "school_level": "primary",
        "emergency_contacts": [{"full_name": "Synthetic Contact", "relationship": "Aunt", "phone": "0770000000", "priority": 1}],
        "consents": [{"guardian": guardian.pk, "kind": kind, "granted": True, "version": "2026-1"} for kind in ("enrolment", "rules", "privacy")],
    }


def test_application_review_approval_creates_one_enrolment(admin_client, application_data, year, grade4):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert created.status_code == 201, created.data
    pk = created.data["id"]
    assert created.data["status"] == "draft"
    assert created.data["revision"] == 1
    assert created.data["academic_year_name"] == year.name
    assert created.data["term_name"] == "Term 1"
    assert created.data["class_section_label"] == str(grade4)
    submitted = admin_client.post(reverse("v1:learners:application-submit", args=[pk]))
    assert submitted.status_code == 200, submitted.data
    assert submitted.data["status"] == "review"
    assert submitted.data["revision"] == created.data["revision"] + 1
    blocked = admin_client.patch(reverse("v1:learners:application-detail", args=[pk]), {"remarks": "changed"}, format="json")
    assert blocked.status_code == 400
    approved = admin_client.post(reverse("v1:learners:application-approve", args=[pk]))
    assert approved.status_code == 200, approved.data
    assert approved.data["status"] == "approved"
    assert approved.data["revision"] == submitted.data["revision"] + 1
    assert approved.data["decided_by"] is not None
    assert Enrolment.objects.filter(learner_id=application_data["learner"], academic_year_id=application_data["academic_year"]).count() == 1
    assert admin_client.post(reverse("v1:learners:application-approve", args=[pk])).status_code == 409


def test_transfer_details_persist_through_review_and_approval(admin_client, application_data):
    application_data.update({
        "admission_type": "transfer", "previous_school_name": "Synthetic School",
        "previous_grade": "Form 2", "transfer_reason": "Family relocation",
        "academic_summary": "Completed mathematics and science.",
    })
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert created.status_code == 201, created.data
    pk = created.data["id"]
    submitted = admin_client.post(reverse("v1:learners:application-submit", args=[pk]))
    assert submitted.status_code == 200, submitted.data
    approved = admin_client.post(reverse("v1:learners:application-approve", args=[pk]))
    assert approved.status_code == 200, approved.data
    fetched = admin_client.get(reverse("v1:learners:application-detail", args=[pk]))
    assert fetched.status_code == 200
    for field in ("previous_school_name", "previous_grade", "transfer_reason", "academic_summary"):
        assert fetched.data[field] == application_data[field]


def test_approval_does_not_misreport_unrelated_integrity_failure(admin_client, application_data, monkeypatch):
    from django.db import IntegrityError
    from apps.learners.models import AdmissionApplication
    from apps.learners.services import enrolment_service

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    assert admin_client.post(reverse("v1:learners:application-submit", args=[pk])).status_code == 200

    def fail_enrol(**kwargs):
        raise IntegrityError("synthetic unrelated integrity failure")

    monkeypatch.setattr(enrolment_service, "enrol", fail_enrol)
    response = admin_client.post(reverse("v1:learners:application-approve", args=[pk]))
    assert response.status_code == 500
    assert "synthetic unrelated" not in str(response.data)
    assert AdmissionApplication.objects.get(pk=pk).status == "review"
    assert not Enrolment.objects.filter(learner_id=application_data["learner"]).exists()


def test_approval_reports_real_learner_year_constraint_as_conflict(admin_client, application_data, monkeypatch):
    from apps.learners.models import AdmissionApplication
    from apps.learners.services import enrolment_service

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    assert admin_client.post(reverse("v1:learners:application-submit", args=[pk])).status_code == 200
    Enrolment.objects.create(learner_id=application_data["learner"],
        academic_year_id=application_data["academic_year"], class_section_id=application_data["class_section"])

    def competing_insert(*, learner, academic_year, class_section, user):
        return Enrolment.objects.create(learner=learner, academic_year=academic_year, class_section=class_section)

    monkeypatch.setattr(enrolment_service, "enrol", competing_insert)
    response = admin_client.post(reverse("v1:learners:application-approve", args=[pk]))
    assert response.status_code == 409
    assert response.data["error"]["code"] == "conflict"
    assert AdmissionApplication.objects.get(pk=pk).status == "review"
    assert Enrolment.objects.filter(learner_id=application_data["learner"], academic_year_id=application_data["academic_year"]).count() == 1


def test_missing_requirements_block_submission(admin_client, application_data):
    application_data["admission_type"] = "transfer"
    application_data["consents"] = []
    application_data["emergency_contacts"] = []
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert created.status_code == 201
    submitted = admin_client.post(reverse("v1:learners:application-submit", args=[created.data["id"]]))
    assert submitted.status_code == 400
    assert {"consents", "emergency_contacts", "previous_school_name"} <= set(submitted.data["error"]["details"])
    assert not Enrolment.objects.filter(learner_id=application_data["learner"]).exists()


def test_unlinked_guardian_cannot_consent(admin_client, application_data, db):
    from apps.learners.models import Guardian
    other = Guardian.objects.create(first_name="Other", last_name="Person")
    application_data["consents"][0]["guardian"] = other.pk
    response = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert response.status_code == 400


def test_fee_responsible_guardian_must_be_linked(admin_client, application_data, guardian):
    from apps.learners.models import Guardian
    other = Guardian.objects.create(first_name="Other", last_name="Person")
    application_data["fee_responsible_guardian"] = other.pk
    url = reverse("v1:learners:application-list")
    assert admin_client.post(url, application_data, format="json").status_code == 400
    application_data["fee_responsible_guardian"] = guardian.pk
    created = admin_client.post(url, application_data, format="json")
    assert created.status_code == 201
    assert created.data["fee_responsible_guardian"] == guardian.pk


def test_consent_edits_keep_prior_decisions_and_unchanged_timestamps(admin_client, application_data):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    original = {c["kind"]: c for c in created.data["consents"]}
    changed = [{"guardian": c["guardian"], "kind": c["kind"], "granted": c["granted"], "version": ("new-version" if c["kind"] == "rules" else c["version"])} for c in created.data["consents"]]
    response = admin_client.patch(reverse("v1:learners:application-detail", args=[created.data["id"]]), {"consents": changed, "expected_revision": created.data["revision"]}, format="json")
    assert response.status_code == 200, response.data
    assert {c["kind"]: c for c in response.data["consents"]}["privacy"]["recorded_at"] == original["privacy"]["recorded_at"]
    previous = response.data["events"][-1]["details"]["previous_consents"]
    assert {c["kind"]: c for c in previous}["rules"]["version"] == original["rules"]["version"]


def test_single_consent_changes_preserve_other_decisions_and_history(admin_client, application_data, guardian):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    url = reverse("v1:learners:application-record-consent", args=[created.data["id"]])
    before = {item["kind"]: item for item in created.data["consents"]}
    first = admin_client.post(url, {"guardian": guardian.pk, "kind": "medical", "granted": False, "version": "medical-v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert first.status_code == 200, first.data
    second = admin_client.post(url, {"guardian": guardian.pk, "kind": "media", "granted": True, "version": "media-v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert second.status_code == 200, second.data
    consents = {item["kind"]: item for item in second.data["consents"]}
    assert set(consents) == {"enrolment", "rules", "privacy", "medical", "media"}
    assert consents["medical"]["granted"] is False and consents["media"]["granted"] is True
    assert consents["privacy"]["recorded_at"] == before["privacy"]["recorded_at"]
    assert any(item["kind"] == "medical" for item in second.data["events"][-1]["details"]["previous_consents"])


def test_same_consent_change_rejects_a_stale_decision(admin_client, application_data, guardian):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    url = reverse("v1:learners:application-record-consent", args=[created.data["id"]])
    first = admin_client.post(url, {"guardian": guardian.pk, "kind": "medical", "granted": True,
                                    "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert first.status_code == 200
    stale = admin_client.post(url, {"guardian": guardian.pk, "kind": "medical", "granted": False,
                                    "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert stale.status_code == 409 and stale.data["error"]["code"] == "stale_application"
    current = next(item for item in first.data["consents"] if item["kind"] == "medical")
    fresh = admin_client.post(url, {"guardian": guardian.pk, "kind": "medical", "granted": False,
                                    "version": "v1", "expected_consent_id": current["id"], "expected_consent_revision": current["revision"]}, format="json")
    assert fresh.status_code == 200
    assert next(item for item in fresh.data["consents"] if item["kind"] == "medical")["granted"] is False


def test_consent_revision_detects_same_timestamp_and_recreated_record(admin_client, application_data, monkeypatch):
    from django.utils import timezone
    from django.utils.dateparse import parse_datetime

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    old = next(item for item in created.data["consents"] if item["kind"] == "privacy")
    monkeypatch.setattr(timezone, "now", lambda: parse_datetime(old["recorded_at"]))
    url = reverse("v1:learners:application-record-consent", args=[created.data["id"]])
    decision = {"guardian": old["guardian"], "kind": "privacy", "granted": False, "version": old["version"],
                "expected_consent_id": old["id"], "expected_consent_revision": old["revision"]}
    updated = admin_client.post(url, decision, format="json")
    assert updated.status_code == 200
    current = next(item for item in updated.data["consents"] if item["kind"] == "privacy")
    assert current["recorded_at"] == old["recorded_at"] and current["revision"] == old["revision"] + 1
    assert admin_client.post(url, decision, format="json").status_code == 409
    detail = reverse("v1:learners:application-detail", args=[created.data["id"]])
    remaining = [{key: item[key] for key in ("guardian", "kind", "granted", "version")}
                 for item in updated.data["consents"] if item["kind"] != "privacy"]
    removed = admin_client.patch(detail, {"consents": remaining, "expected_revision": updated.data["revision"]}, format="json")
    assert removed.status_code == 200
    new_decision = {**decision, "expected_consent_id": None, "expected_consent_revision": None}
    recreated = admin_client.post(url, new_decision, format="json")
    assert recreated.status_code == 200
    new = next(item for item in recreated.data["consents"] if item["kind"] == "privacy")
    assert new["id"] != current["id"]
    assert admin_client.post(url, {**decision, "expected_consent_id": current["id"],
                                   "expected_consent_revision": current["revision"]}, format="json").status_code == 409


def test_sensitive_edits_require_a_version_and_reject_stale_bulk_replacement(admin_client, application_data, guardian):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    detail = reverse("v1:learners:application-detail", args=[pk])
    consent_url = reverse("v1:learners:application-record-consent", args=[pk])
    decision = {"guardian": guardian.pk, "kind": "medical", "granted": True, "version": "v1"}
    assert admin_client.post(consent_url, decision, format="json").status_code == 400
    assert admin_client.patch(detail, {"consents": []}, format="json").status_code == 400
    assert admin_client.patch(detail, {"emergency_contacts": []}, format="json").status_code == 400
    assert admin_client.post(consent_url, {**decision, "expected_consent_id": None, "expected_consent_revision": None}, format="json").status_code == 200
    stale = admin_client.patch(detail, {"consents": [], "expected_revision": created.data["revision"]}, format="json")
    assert stale.status_code == 409
    current = admin_client.get(detail).data
    assert any(item["kind"] == "medical" and item["granted"] for item in current["consents"])
    assert current["emergency_contacts"]


def test_single_consent_requires_linked_guardian_and_edit_permission(admin_client, teacher_client, application_data):
    from apps.learners.models import Guardian
    from rest_framework.test import APIClient

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    other = Guardian.objects.create(first_name="Synthetic", last_name="Unlinked")
    url = reverse("v1:learners:application-record-consent", args=[created.data["id"]])
    body = {"guardian": other.pk, "kind": "medical", "granted": True, "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}
    assert admin_client.post(url, body, format="json").status_code == 400
    assert teacher_client.post(url, body, format="json").status_code == 403
    assert APIClient().post(url, body, format="json").status_code in (401, 403)
    current = admin_client.get(reverse("v1:learners:application-detail", args=[created.data["id"]]))
    assert {item["kind"] for item in current.data["consents"]} == {"enrolment", "rules", "privacy"}


def test_single_consent_cannot_change_a_submitted_application(admin_client, application_data, guardian):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    assert admin_client.post(reverse("v1:learners:application-submit", args=[pk])).status_code == 200
    response = admin_client.post(reverse("v1:learners:application-record-consent", args=[pk]),
                                 {"guardian": guardian.pk, "kind": "medical", "granted": True, "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert response.status_code == 409


def test_stale_application_version_refuses_to_overwrite_another_edit(admin_client, application_data):
    from apps.learners.models import AdmissionApplication

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    version = created.data["revision"]
    assert "expected_updated_at" not in created.data
    url = reverse("v1:learners:application-detail", args=[pk])
    first = admin_client.patch(url, {"previous_grade": "First edit", "expected_revision": version}, format="json")
    assert first.status_code == 200, first.data
    stale = admin_client.patch(url, {"previous_grade": "Stale edit", "expected_revision": version}, format="json")
    assert stale.status_code == 409 and stale.data["error"]["code"] == "stale_application"
    application = AdmissionApplication.objects.get(pk=pk)
    assert application.previous_grade == "First edit"
    assert application.events.filter(action="edited").count() == 1
    fresh = admin_client.patch(url, {"previous_grade": "Fresh edit", "expected_revision": first.data["revision"]}, format="json")
    assert fresh.status_code == 200 and fresh.data["previous_grade"] == "Fresh edit"


def test_revision_detects_stale_edit_even_when_timestamps_match(admin_client, application_data, monkeypatch):
    from django.utils.dateparse import parse_datetime
    from django.utils import timezone

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    monkeypatch.setattr(timezone, "now", lambda: parse_datetime(created.data["updated_at"]))
    url = reverse("v1:learners:application-detail", args=[created.data["id"]])
    first = admin_client.patch(url, {"remarks": "First edit", "expected_revision": created.data["revision"]}, format="json")
    assert first.status_code == 200
    assert first.data["updated_at"] == created.data["updated_at"]
    assert first.data["revision"] == created.data["revision"] + 1
    stale = admin_client.patch(url, {"remarks": "Stale edit", "expected_revision": created.data["revision"]}, format="json")
    assert stale.status_code == 409
    assert admin_client.get(url).data["remarks"] == "First edit"


def test_consent_change_invalidates_an_open_contacts_editor(admin_client, application_data, guardian):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    consent = admin_client.post(reverse("v1:learners:application-record-consent", args=[pk]),
        {"guardian": guardian.pk, "kind": "medical", "granted": True, "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert consent.status_code == 200
    contacts = [{"full_name": "Stale contact", "relationship": "Aunt", "phone": "0770000000", "priority": 1}]
    stale = admin_client.patch(reverse("v1:learners:application-detail", args=[pk]),
        {"emergency_contacts": contacts, "expected_revision": created.data["revision"]}, format="json")
    assert stale.status_code == 409 and stale.data["error"]["code"] == "stale_application"
    current = admin_client.get(reverse("v1:learners:application-detail", args=[pk])).data
    assert current["emergency_contacts"][0]["full_name"] == "Synthetic Contact"
    assert any(item["kind"] == "medical" for item in current["consents"])


def test_application_version_is_required_for_existing_api_clients(admin_client, application_data):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    response = admin_client.patch(reverse("v1:learners:application-detail", args=[created.data["id"]]),
                                  {"previous_grade": "Legacy client"}, format="json")
    assert response.status_code == 400
    current = admin_client.get(reverse("v1:learners:application-detail", args=[created.data["id"]]))
    assert current.data["previous_grade"] != "Legacy client"


def test_single_consent_rolls_back_if_response_storage_fails(admin_client, application_data, guardian, monkeypatch):
    from apps.learners import admission_applications
    from apps.learners.document_policy import AdmissionPolicyUnavailable
    from apps.learners.models import AdmissionApplication

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    def unavailable(application):
        raise AdmissionPolicyUnavailable()
    monkeypatch.setattr(admission_applications, "requirements_for", unavailable)
    response = admin_client.post(reverse("v1:learners:application-record-consent", args=[created.data["id"]]),
                                 {"guardian": guardian.pk, "kind": "medical", "granted": True, "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json")
    assert response.status_code == 503
    application = AdmissionApplication.objects.get(pk=created.data["id"])
    assert not application.consents.filter(kind="medical").exists()
    assert not application.events.filter(action="edited").exists()


@pytest.fixture
def fresh_transaction_catalog(transactional_db):
    from django.core.management import call_command
    call_command("seed_foundation", verbosity=0)


@pytest.mark.django_db(transaction=True)
def test_concurrent_single_consent_changes_preserve_both(fresh_transaction_catalog, application_data, guardian):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import close_old_connections, connections
    from rest_framework.test import APIClient
    from apps.accounts.models import Role, User
    from apps.learners.models import AdmissionApplication

    user = User.objects.create_user(username="synthetic_consent_editor", password="Test-Password-42")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    created = client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert created.status_code == 201
    pk = created.data["id"]
    url = reverse("v1:learners:application-record-consent", args=[pk])
    barrier = Barrier(2, timeout=10)

    def record(kind):
        close_old_connections()
        try:
            worker = APIClient()
            worker.force_authenticate(user=user)
            barrier.wait()
            return worker.post(url, {"guardian": guardian.pk, "kind": kind, "granted": True, "version": "v1", "expected_consent_id": None, "expected_consent_revision": None}, format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(record, ("medical", "media")))
    assert results == [200, 200]
    application = AdmissionApplication.objects.get(pk=pk)
    assert set(application.consents.values_list("kind", flat=True)) == {"enrolment", "rules", "privacy", "medical", "media"}
    assert application.events.filter(action="edited").count() == 2


def test_emergency_contacts_can_be_corrected_and_incomplete_entries_are_rejected(admin_client, application_data):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    url = reverse("v1:learners:application-detail", args=[created.data["id"]])
    invalid = admin_client.patch(url, {"emergency_contacts": [{"phone": "0770000000"}]}, format="json")
    assert invalid.status_code == 400
    contacts = [{"full_name": "First Contact", "relationship": "Aunt", "phone": "0770000001", "priority": 1, "authorised_to_collect": True}, {"full_name": "Second Contact", "relationship": "Uncle", "phone": "0770000002", "priority": 2, "alternative_phone": "0770000003", "address": "Test address"}]
    updated = admin_client.patch(url, {"emergency_contacts": contacts, "expected_revision": created.data["revision"]}, format="json")
    assert updated.status_code == 200
    assert len(updated.data["emergency_contacts"]) == 2
    assert updated.data["emergency_contacts"][0]["authorised_to_collect"] is True
    assert updated.data["emergency_contacts"][1]["alternative_phone"] == "0770000003"
    assert updated.data["events"][-1]["details"]["previous_contacts"][0]["full_name"] == "Synthetic Contact"


def test_partial_consent_entries_return_validation_error(admin_client, application_data):
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    response = admin_client.patch(reverse("v1:learners:application-detail", args=[created.data["id"]]), {"consents": [{"kind": "media"}]}, format="json")
    assert response.status_code == 400


def test_teacher_cannot_access_admission_applications(teacher_client, application_data):
    assert teacher_client.get(reverse("v1:learners:application-list")).status_code == 403
    assert teacher_client.post(reverse("v1:learners:application-list"), application_data, format="json").status_code == 403


def test_duplicate_approval_does_not_create_second_enrolment(admin_client, application_data):
    applications = [admin_client.post(reverse("v1:learners:application-list"), application_data, format="json").data["id"] for _ in range(2)]
    for pk in applications:
        assert admin_client.post(reverse("v1:learners:application-submit", args=[pk])).status_code == 200
    assert admin_client.post(reverse("v1:learners:application-approve", args=[applications[0]])).status_code == 200
    assert admin_client.post(reverse("v1:learners:application-approve", args=[applications[1]])).status_code == 409
    assert Enrolment.objects.filter(learner_id=application_data["learner"], academic_year_id=application_data["academic_year"]).count() == 1


def test_rejection_requires_reason_and_creates_no_enrolment(admin_client, application_data):
    application = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json").data["id"]
    assert admin_client.post(reverse("v1:learners:application-submit", args=[application])).status_code == 200
    url = reverse("v1:learners:application-reject", args=[application])
    assert admin_client.post(url, {"reason": " "}, format="json").status_code == 400
    rejected = admin_client.post(url, {"reason": "Placement unavailable"}, format="json")
    assert rejected.status_code == 200
    assert rejected.data["status"] == "rejected"
    assert not Enrolment.objects.filter(learner_id=application_data["learner"]).exists()


def test_review_can_return_for_correction_and_records_history(admin_client, application_data):
    application = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json").data["id"]
    assert admin_client.post(reverse("v1:learners:application-submit", args=[application])).status_code == 200
    url = reverse("v1:learners:application-return-for-correction", args=[application])
    returned = admin_client.post(url, {"reason": "Please correct the previous grade"}, format="json")
    assert returned.status_code == 200
    detail = reverse("v1:learners:application-detail", args=[application])
    revised = admin_client.patch(detail, {"previous_grade": "Grade 6", "expected_revision": returned.data["revision"]}, format="json")
    assert revised.status_code == 200
    assert [event["action"] for event in revised.data["events"]] == ["created", "submitted", "returned", "edited"]
    assert revised.data["events"][2]["note"] == "Please correct the previous grade"
    assert revised.data["events"][3]["note"] == "previous_grade"
    assert revised.data["events"][3]["details"]["changes"]["previous_grade"] == {"before": "", "after": "Grade 6"}
    assert admin_client.post(url, {"reason": "repeat"}, format="json").status_code == 409


def test_admission_documents_are_private_and_permission_checked(admin_client, teacher_client, application_data, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "public-media"
    settings.PRIVATE_ADMISSION_ROOT = tmp_path / "private_admission_documents"
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert created.status_code == 201
    application_id = created.data["id"]
    upload = admin_client.post(reverse("v1:learners:application-document-upload"), {
        "application": application_id, "document_type": "birth_certificate", "title": "Certificate",
        "file": SimpleUploadedFile("synthetic.pdf", b"synthetic document", content_type="application/pdf"),
    }, format="multipart")
    assert upload.status_code == 201, upload.data
    assert "file" not in upload.data
    pk = upload.data["id"]
    from apps.learners.models import AdmissionDocument
    stored = AdmissionDocument.objects.get(pk=pk)
    assert stored.file.storage.location == str(tmp_path / "private_admission_documents")
    with pytest.raises(ValueError):
        stored.file.url
    assert teacher_client.get(reverse("v1:learners:application-document-download", args=[pk])).status_code == 403
    downloaded = admin_client.get(reverse("v1:learners:application-document-download", args=[pk]))
    assert downloaded.status_code == 200
    assert b"".join(downloaded.streaming_content) == b"synthetic document"
    verified = admin_client.post(reverse("v1:learners:application-document-verify", args=[pk]))
    assert verified.status_code == 200
    assert verified.data["verified_by"] is not None
    assert admin_client.post(reverse("v1:learners:application-document-verify", args=[pk])).status_code == 409


def test_admission_document_rejects_disallowed_file(admin_client, application_data, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.PRIVATE_ADMISSION_ROOT = tmp_path / "private_admission_documents"
    app = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    response = admin_client.post(reverse("v1:learners:application-document-upload"), {
        "application": app.data["id"], "document_type": "other", "title": "Bad",
        "file": SimpleUploadedFile("bad.exe", b"bad"),
    }, format="multipart")
    assert response.status_code == 400


def test_configured_documents_gate_submission_and_approval(admin_client, application_data, settings):
    settings.ADMISSION_DOCUMENT_RULES = json.dumps([
        {"document_type": "transfer_letter", "admission_type": "transfer", "required_at": "submission"},
        {"document_type": "birth_certificate", "required_at": "approval", "verification_required": True},
        {"document_type": "exam_results", "school_level": "secondary", "required_at": "submission"},
    ])
    application_data.update(admission_type="transfer", previous_school_name="Synthetic school")
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert created.status_code == 201, created.data
    assert {r["document_type"] for r in created.data["document_requirements"]} == {"transfer_letter", "birth_certificate"}
    pk = created.data["id"]
    submit = reverse("v1:learners:application-submit", args=[pk])
    approve = reverse("v1:learners:application-approve", args=[pk])
    assert admin_client.post(submit).status_code == 400
    upload_url = reverse("v1:learners:application-document-upload")

    def upload(kind):
        response = admin_client.post(upload_url, {"application": pk, "document_type": kind, "title": kind,
            "file": SimpleUploadedFile(f"{kind}.pdf", b"synthetic document")}, format="multipart")
        assert response.status_code == 201, response.data
        return response.data["id"]

    upload("transfer_letter")
    assert admin_client.post(submit).status_code == 200
    assert admin_client.post(approve).status_code == 400
    assert admin_client.post(reverse("v1:learners:application-return-for-correction", args=[pk]), {"reason": "Add the certificate"}, format="json").status_code == 200
    certificate = upload("birth_certificate")
    assert admin_client.post(submit).status_code == 200
    assert admin_client.post(approve).status_code == 400
    assert admin_client.post(reverse("v1:learners:application-document-verify", args=[certificate])).status_code == 200
    assert admin_client.post(approve).status_code == 200


@pytest.mark.parametrize("invalid", ["not json", "{}", '[{"document_type":"unknown","required_at":"submission"}]', '[{"document_type":"photo","required_at":"submission","verification_required":"yes"}]'])
def test_invalid_document_policy_blocks_application_creation_without_partial_record(admin_client, application_data, settings, invalid):
    from apps.learners.models import AdmissionApplication
    settings.ADMISSION_DOCUMENT_RULES = invalid
    response = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert response.status_code == 503
    assert not AdmissionApplication.objects.exists()


def test_invalid_document_policy_cannot_advance_existing_application(admin_client, application_data, settings):
    from apps.learners.models import AdmissionApplication
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    settings.ADMISSION_DOCUMENT_RULES = "invalid"
    response = admin_client.post(reverse("v1:learners:application-submit", args=[created.data["id"]]))
    assert response.status_code == 503
    assert AdmissionApplication.objects.get(pk=created.data["id"]).status == "draft"
    assert not Enrolment.objects.filter(learner_id=application_data["learner"]).exists()


def test_failed_admission_create_response_rolls_back_draft(admin_client, application_data, monkeypatch):
    from apps.learners import admission_applications
    from apps.learners.document_policy import AdmissionPolicyUnavailable
    from apps.learners.models import AdmissionApplication

    def unavailable(application):
        raise AdmissionPolicyUnavailable()
    monkeypatch.setattr(admission_applications, "requirements_for", unavailable)
    response = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    assert response.status_code == 503
    assert not AdmissionApplication.objects.filter(learner_id=application_data["learner"]).exists()


def test_failed_admission_edit_response_rolls_back_changes(admin_client, application_data, monkeypatch):
    from apps.learners import admission_applications
    from apps.learners.document_policy import AdmissionPolicyUnavailable
    from apps.learners.models import AdmissionApplication

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    def unavailable(application):
        raise AdmissionPolicyUnavailable()
    monkeypatch.setattr(admission_applications, "requirements_for", unavailable)
    response = admin_client.patch(reverse("v1:learners:application-detail", args=[created.data["id"]]),
                                  {"previous_grade": "Synthetic changed grade", "expected_revision": created.data["revision"]}, format="json")
    assert response.status_code == 503
    application = AdmissionApplication.objects.get(pk=created.data["id"])
    assert application.previous_grade == ""
    assert not application.events.filter(action="edited").exists()


@pytest.mark.parametrize("action", ["submit", "approve", "reject", "return-for-correction"])
def test_failed_admission_action_response_rolls_back_decision(admin_client, application_data, monkeypatch, action):
    from apps.learners import admission_applications
    from apps.learners.document_policy import AdmissionPolicyUnavailable
    from apps.learners.models import AdmissionApplication

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    if action != "submit":
        assert admin_client.post(reverse("v1:learners:application-submit", args=[pk])).status_code == 200
    calls = []
    def fail_during_response(application):
        calls.append(1)
        # Submit and approve check requirements before building the response.
        if action in ("submit", "approve") and len(calls) == 1:
            return []
        raise AdmissionPolicyUnavailable()
    monkeypatch.setattr(admission_applications, "requirements_for", fail_during_response)
    url = reverse(f"v1:learners:application-{action}", args=[pk])
    response = admin_client.post(url, {"reason": "Synthetic correction"}, format="json")
    assert response.status_code == 503
    application = AdmissionApplication.objects.get(pk=pk)
    assert application.status == ("draft" if action == "submit" else "review")
    assert application.enrolment_id is None
    assert not Enrolment.objects.filter(learner_id=application_data["learner"]).exists()
    event_action = {"submit": "submitted", "approve": "approved", "reject": "rejected", "return-for-correction": "returned"}[action]
    assert application.events.filter(action=event_action).count() == 0


def test_missing_physical_document_does_not_satisfy_rule(admin_client, application_data, settings):
    from apps.learners.models import AdmissionDocument
    settings.ADMISSION_DOCUMENT_RULES = json.dumps([{"document_type": "birth_certificate", "required_at": "submission"}])
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    response = admin_client.post(reverse("v1:learners:application-document-upload"), {"application": pk, "document_type": "birth_certificate", "title": "Synthetic", "file": SimpleUploadedFile("test.pdf", b"synthetic")}, format="multipart")
    assert response.status_code == 201
    document = AdmissionDocument.objects.get(pk=response.data["id"])
    document.file.delete(save=False)  # isolated synthetic file only
    assert admin_client.post(reverse("v1:learners:application-submit", args=[pk])).status_code == 400


def test_missing_admission_document_cannot_be_marked_verified(admin_client, application_data):
    from apps.learners.models import AdmissionDocument

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    document = AdmissionDocument.objects.create(application_id=created.data["id"], document_type="birth_certificate",
                                                title="Synthetic", file="documents/missing-synthetic.pdf")
    response = admin_client.post(reverse("v1:learners:application-document-verify", args=[document.pk]))
    assert response.status_code == 409 and response.data["error"]["code"] == "document_missing"
    document.refresh_from_db()
    assert document.verified_at is None and document.verified_by_id is None


def test_unavailable_document_storage_cannot_mark_verification(admin_client, application_data, monkeypatch):
    from django.core.exceptions import SuspiciousFileOperation
    from apps.learners.models import AdmissionDocument

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    document = AdmissionDocument.objects.create(application_id=created.data["id"], document_type="birth_certificate",
                                                title="Synthetic", file="documents/synthetic.pdf")
    def fail_exists(name):
        raise SuspiciousFileOperation("synthetic private path")
    monkeypatch.setattr(document.file.storage, "exists", fail_exists)
    response = admin_client.post(reverse("v1:learners:application-document-verify", args=[document.pk]))
    assert response.status_code == 503 and response.data["error"]["code"] == "document_storage_unavailable"
    assert "synthetic private path" not in str(response.data)
    document.refresh_from_db()
    assert document.verified_at is None and document.verified_by_id is None


def test_failed_admission_upload_removes_new_file_and_rolls_back(admin_client, application_data, settings, monkeypatch):
    from apps.learners.models import AdmissionDocument

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    original_save = AdmissionDocument.save
    def fail_after_upload(instance, *args, **kwargs):
        if instance.pk and instance.file:
            raise RuntimeError("synthetic database failure")
        return original_save(instance, *args, **kwargs)
    monkeypatch.setattr(AdmissionDocument, "save", fail_after_upload)
    response = admin_client.post(reverse("v1:learners:application-document-upload"),
        {"application": created.data["id"], "document_type": "birth_certificate", "title": "Synthetic",
         "file": SimpleUploadedFile("synthetic.pdf", b"synthetic private document")}, format="multipart")
    assert response.status_code == 500
    assert "synthetic database failure" not in str(response.data)
    assert not AdmissionDocument.objects.filter(application_id=created.data["id"]).exists()
    assert not any(path.is_file() for path in settings.PRIVATE_ADMISSION_ROOT.rglob("*"))


def test_uncertain_admission_upload_commit_retains_file_for_review(admin_client, application_data, monkeypatch, caplog):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from django.db import transaction
    from apps.learners import admission_documents
    from apps.learners.models import AdmissionDocument

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    original_atomic = transaction.atomic
    @contextmanager
    def uncertain_commit():
        with original_atomic():
            yield
        raise RuntimeError("synthetic uncertain commit")
    monkeypatch.setattr(admission_documents, "transaction", SimpleNamespace(atomic=uncertain_commit))
    response = admin_client.post(reverse("v1:learners:application-document-upload"),
        {"application": created.data["id"], "document_type": "birth_certificate", "title": "Synthetic",
         "file": SimpleUploadedFile("synthetic.pdf", b"synthetic private document")}, format="multipart")
    assert response.status_code == 500
    document = AdmissionDocument.objects.get(application_id=created.data["id"])
    assert document.file.storage.exists(document.file.name)
    assert any("commit outcome is uncertain" in record.getMessage() for record in caplog.records)


def test_admission_document_list_paginates_for_the_requested_application(admin_client, application_data):
    from apps.learners.models import AdmissionDocument

    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    AdmissionDocument.objects.bulk_create([
        AdmissionDocument(application_id=pk, document_type="other", title=f"Synthetic document {index}",
                          file=f"documents/synthetic-{index}.pdf") for index in range(27)
    ])
    url = reverse("v1:learners:application-document-list")
    first = admin_client.get(url, {"application": pk, "page": 1})
    second = admin_client.get(url, {"application": pk, "page": 2})
    assert first.status_code == second.status_code == 200
    assert first.data["count"] == second.data["count"] == 27
    assert len(first.data["results"]) == 25 and len(second.data["results"]) == 2
    assert {row["id"] for row in first.data["results"]}.isdisjoint(row["id"] for row in second.data["results"])
    assert all("file" not in row for row in first.data["results"] + second.data["results"])


def test_application_list_paginates_and_filters_by_learner(admin_client, application_data):
    from apps.learners.models import AdmissionApplication, Learner

    common = {key: application_data[key] for key in ("admission_type", "school_level")}
    common.update(academic_year_id=application_data["academic_year"], term_id=application_data["term"],
                  class_section_id=application_data["class_section"])
    AdmissionApplication.objects.bulk_create([
        AdmissionApplication(learner_id=application_data["learner"], **common) for _ in range(27)
    ])
    other = Learner.objects.create(admission_no="SYN-OTHER-PAGE", first_name="Synthetic", last_name="Other", gender="female")
    AdmissionApplication.objects.create(learner=other, **common)
    url = reverse("v1:learners:application-list")
    first = admin_client.get(url, {"learner": application_data["learner"], "page": 1})
    second = admin_client.get(url, {"learner": application_data["learner"], "page": 2})
    assert first.status_code == second.status_code == 200
    assert first.data["count"] == second.data["count"] == 27
    assert len(first.data["results"]) == 25 and len(second.data["results"]) == 2
    assert {row["id"] for row in first.data["results"]}.isdisjoint(row["id"] for row in second.data["results"])
    assert all(row["learner"] == application_data["learner"] for row in first.data["results"] + second.data["results"])


def test_document_storage_error_does_not_advance_application(admin_client, application_data, settings, monkeypatch):
    from django.core.exceptions import SuspiciousFileOperation
    from apps.learners.models import AdmissionApplication, AdmissionDocument
    settings.ADMISSION_DOCUMENT_RULES = json.dumps([{"document_type": "birth_certificate", "required_at": "submission"}])
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    pk = created.data["id"]
    document = AdmissionDocument.objects.create(application_id=pk, document_type="birth_certificate", title="Synthetic", file="documents/synthetic.pdf")
    def fail_exists(name):
        raise SuspiciousFileOperation("synthetic path error")
    monkeypatch.setattr(document.file.storage, "exists", fail_exists)
    response = admin_client.post(reverse("v1:learners:application-submit", args=[pk]))
    assert response.status_code == 503
    assert AdmissionApplication.objects.get(pk=pk).status == "draft"


def test_document_status_is_hidden_without_document_permission(admin_client, application_data, settings):
    from apps.accounts.models import PermissionModule, Role, RolePermission, User
    from rest_framework.test import APIClient

    settings.ADMISSION_DOCUMENT_RULES = json.dumps([{"document_type": "guardianship", "required_at": "submission"}])
    created = admin_client.post(reverse("v1:learners:application-list"), application_data, format="json")
    role = Role.objects.create(code="synthetic_admissions", name="Synthetic admissions")
    RolePermission.objects.create(role=role, module=PermissionModule.objects.get(code="learners.enrolment"), can_view=True, can_change=True)
    user = User.objects.create_user(username="synthetic_admissions", password="synthetic-password")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)
    detail = client.get(reverse("v1:learners:application-detail", args=[created.data["id"]]))
    assert detail.status_code == 200
    assert detail.data["document_requirements"] == []
    rejected = client.post(reverse("v1:learners:application-submit", args=[created.data["id"]]))
    assert rejected.status_code == 400
    assert "guardianship" not in str(rejected.data).lower()
