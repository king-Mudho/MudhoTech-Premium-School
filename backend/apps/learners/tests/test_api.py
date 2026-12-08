"""Learner API: endpoints, permissions, pagination, CSV export."""

import pytest
from datetime import timedelta
from django.urls import reverse
from django.utils import timezone

from apps.learners.models import Enrolment, Guardian, Learner
from apps.learners.services import enrolment_service


@pytest.mark.django_db
def test_admission_personal_information_round_trips(admin_client):
    payload = {
        "first_name": "Tariro", "middle_name": "Rudo", "last_name": "Moyo",
        "gender": "female", "date_of_birth": "2014-05-01", "nationality": "Zimbabwean",
        "country_of_birth": "Zimbabwe", "place_of_birth": "Harare",
        "home_language": "Shona", "other_languages": "English",
        "current_address": "Synthetic address", "previous_school": "Synthetic school",
        "create_login": False,
    }
    response = admin_client.post(reverse("v1:learners:learner-list"), payload, format="json")
    assert response.status_code == 201
    assert response.data["full_name"] == "Tariro Rudo Moyo"
    detail = admin_client.get(reverse("v1:learners:learner-detail", args=[response.data["id"]]))
    for field in ("middle_name", "nationality", "country_of_birth", "place_of_birth", "home_language", "other_languages", "current_address", "previous_school"):
        assert detail.data[field] == payload[field]
    updated = admin_client.patch(reverse("v1:learners:learner-detail", args=[response.data["id"]]), {"home_language": "Ndebele"}, format="json")
    assert updated.status_code == 200
    assert updated.data["home_language"] == "Ndebele"


@pytest.mark.django_db
def test_future_birth_date_is_rejected_on_creation_and_update(admin_client, learner):
    future = (timezone.localdate() + timedelta(days=1)).isoformat()
    create = admin_client.post(reverse("v1:learners:learner-list"), {"first_name": "Test", "last_name": "Learner", "gender": "female", "date_of_birth": future, "nationality": "Zimbabwean", "create_login": False}, format="json")
    assert create.status_code == 400
    update = admin_client.patch(reverse("v1:learners:learner-detail", args=[learner.id]), {"date_of_birth": future}, format="json")
    assert update.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("omitted", ["date_of_birth", "nationality"])
def test_admission_requires_birth_date_and_nationality(admin_client, omitted):
    payload = {"first_name": "Test", "last_name": "Learner", "gender": "female", "date_of_birth": "2014-01-01", "nationality": "Zimbabwean", "create_login": False}
    del payload[omitted]
    response = admin_client.post(reverse("v1:learners:learner-list"), payload, format="json")
    assert response.status_code == 400
    assert not Learner.objects.filter(first_name="Test", last_name="Learner").exists()


@pytest.mark.django_db
def test_admit_a_learner_allocates_an_admission_number(admin_client):
    response = admin_client.post(
        reverse("v1:learners:learner-list"),
        {"first_name": "Tanaka", "last_name": "Moyo", "gender": "female", "date_of_birth": "2014-01-01", "nationality": "Zimbabwean"},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["admission_no"].startswith("ADM")
    assert response.data["username"]  # portal login provisioned


@pytest.mark.django_db
def test_admit_without_a_login(admin_client):
    response = admin_client.post(
        reverse("v1:learners:learner-list"),
        {
            "first_name": "No",
            "last_name": "Login",
            "gender": "male",
            "date_of_birth": "2014-01-01",
            "nationality": "Zimbabwean",
            "create_login": False,
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["username"] is None


@pytest.mark.django_db
def test_duplicate_admission_number_returns_409(admin_client, learner):
    response = admin_client.post(
        reverse("v1:learners:learner-list"),
        {
            "admission_no": "ADM00001",
            "first_name": "Clash",
            "last_name": "Case",
            "gender": "male",
            "date_of_birth": "2014-01-01",
            "nationality": "Zimbabwean",
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "admission_no_taken"


@pytest.mark.django_db
def test_learner_list_is_paginated_and_searchable(admin_client, learner):
    response = admin_client.get(reverse("v1:learners:learner-list"))
    assert response.status_code == 200
    for key in ("count", "page", "page_size", "total_pages", "results"):
        assert key in response.data

    hit = admin_client.get(reverse("v1:learners:learner-list"), {"search": "Tanaka"})
    assert hit.data["count"] == 1

    miss = admin_client.get(reverse("v1:learners:learner-list"), {"search": "zzzz"})
    assert miss.data["count"] == 0


@pytest.mark.django_db
def test_nurse_can_search_for_learner_beyond_first_page(db, seeded):
    from apps.accounts.models import Role, User
    from rest_framework.test import APIClient

    nurse = User.objects.create_user(username="search_nurse", password="synthetic")
    nurse.roles.add(Role.objects.get(code="school_nurse"))
    Learner.objects.bulk_create([
        Learner(admission_no=f"SYN-{i:04}", first_name="Synthetic", last_name=f"Pupil{i:04}", gender="female")
        for i in range(225)
    ])
    target = Learner.objects.create(admission_no="ZZZ-9999", first_name="Lastpage", last_name="Testlearner", gender="female")
    client = APIClient()
    client.force_authenticate(user=nurse)

    first_page = client.get(reverse("v1:learners:learner-list"), {"page_size": 200})
    assert first_page.status_code == 200
    assert target.pk not in [row["id"] for row in first_page.data["results"]]
    for term in ("Lastpage", "ZZZ-9999"):
        result = client.get(reverse("v1:learners:learner-list"), {"search": term, "page_size": 20})
        assert result.status_code == 200
        assert [row["id"] for row in result.data["results"]] == [target.pk]


@pytest.mark.django_db
def test_learners_can_be_filtered_by_class(admin_client, learner, year, grade4):
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    response = admin_client.get(
        reverse("v1:learners:learner-list"),
        {"academic_year": year.id, "class_section": grade4.id},
    )
    assert response.data["count"] == 1


@pytest.mark.django_db
def test_withdraw_and_reactivate_a_learner(admin_client, learner):
    url = reverse("v1:learners:learner-set-active", args=[learner.id])

    off = admin_client.post(url, {"is_active": False}, format="json")
    assert off.status_code == 200
    assert off.data["is_active"] is False
    assert off.data["deactivated_on"] is not None

    on = admin_client.post(url, {"is_active": True}, format="json")
    assert on.data["is_active"] is True


@pytest.mark.django_db
def test_delete_is_a_soft_delete(admin_client, learner):
    response = admin_client.delete(
        reverse("v1:learners:learner-detail", args=[learner.id])
    )
    assert response.status_code == 204
    assert not Learner.objects.filter(pk=learner.id).exists()
    assert Learner.all_objects.filter(pk=learner.id).exists()


@pytest.mark.django_db
def test_link_a_guardian_and_read_siblings(admin_client, learner, guardian, seeded):
    link = admin_client.post(
        reverse("v1:learners:learner-add-guardian", args=[learner.id]),
        {"guardian": guardian.id, "relationship": "mother", "is_primary": True},
        format="json",
    )
    assert link.status_code == 201
    assert link.data["is_primary"] is True

    sibling = Learner.objects.create(
        admission_no="ADM00002", first_name="Sib", last_name="Chikwati", gender="male"
    )
    admin_client.post(
        reverse("v1:learners:learner-add-guardian", args=[sibling.id]),
        {"guardian": guardian.id, "relationship": "mother"},
        format="json",
    )

    siblings = admin_client.get(
        reverse("v1:learners:learner-siblings", args=[learner.id])
    )
    assert siblings.status_code == 200
    assert len(siblings.data) == 1
    assert siblings.data[0]["admission_no"] == "ADM00002"


@pytest.mark.django_db
def test_linking_the_same_guardian_twice_returns_409(admin_client, learner, guardian):
    url = reverse("v1:learners:learner-add-guardian", args=[learner.id])
    admin_client.post(url, {"guardian": guardian.id}, format="json")
    again = admin_client.post(url, {"guardian": guardian.id}, format="json")
    assert again.status_code == 409
    assert again.data["error"]["code"] == "already_linked"


@pytest.mark.django_db
def test_enrolment_conflict_returns_409(admin_client, learner, year, grade4, grade5):
    url = reverse("v1:learners:enrolment-list")
    admin_client.post(
        url,
        {"learner": learner.id, "academic_year": year.id, "class_section": grade4.id},
        format="json",
    )
    again = admin_client.post(
        url,
        {"learner": learner.id, "academic_year": year.id, "class_section": grade5.id},
        format="json",
    )
    assert again.status_code == 409
    assert again.data["error"]["code"] == "already_enrolled"


@pytest.mark.django_db
def test_class_register_endpoint(admin_client, learner, year, grade4):
    enrolment_service.enrol(
        learner=learner, academic_year=year, class_section=grade4, roll_no="01"
    )
    response = admin_client.get(
        reverse("v1:learners:class-register"),
        {"academic_year": year.id, "class_section": grade4.id},
    )
    assert response.status_code == 200
    assert len(response.data) == 1
    assert response.data[0]["admission_no"] == "ADM00001"


@pytest.mark.django_db
def test_class_register_requires_parameters(admin_client):
    response = admin_client.get(reverse("v1:learners:class-register"))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


@pytest.mark.django_db
def test_promotion_endpoint(admin_client, learner, year, next_year, grade4, grade5):
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    response = admin_client.post(
        reverse("v1:learners:promote"),
        {
            "from_year": year.id,
            "to_year": next_year.id,
            "mapping": {str(grade4.id): grade5.id},
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["promoted"] == 1
    assert Enrolment.objects.filter(learner=learner).count() == 2


@pytest.mark.django_db
def test_promotion_rejects_the_same_year(admin_client, year, grade4, grade5):
    response = admin_client.post(
        reverse("v1:learners:promote"),
        {"from_year": year.id, "to_year": year.id, "mapping": {str(grade4.id): grade5.id}},
        format="json",
    )
    assert response.status_code == 400
    assert "to_year" in response.data["error"]["details"]


@pytest.mark.django_db
def test_csv_export(admin_client, learner):
    """Step 6 — legacy offered a CSV export of students."""
    response = admin_client.get(reverse("v1:learners:learner-export"))
    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    body = response.content.decode()
    assert "Admission No" in body
    assert "ADM00001" in body
    assert "Tanaka" in body


@pytest.mark.django_db
def test_summary_endpoint(admin_client, learner, guardian):
    response = admin_client.get(reverse("v1:learners:summary"))
    assert response.status_code == 200
    assert response.data["total"] == 1
    assert response.data["active"] == 1
    assert response.data["guardians"] == 1


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_teacher_can_read_learners_but_not_create(teacher_client, learner):
    assert teacher_client.get(reverse("v1:learners:learner-list")).status_code == 200

    response = teacher_client.post(
        reverse("v1:learners:learner-list"),
        {"first_name": "No", "last_name": "Way", "gender": "male"},
        format="json",
    )
    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"


@pytest.mark.django_db
def test_teacher_cannot_promote(teacher_client, year, next_year, grade4, grade5):
    """Promotion is an approval-grade action on academics.promotion."""
    response = teacher_client.post(
        reverse("v1:learners:promote"),
        {
            "from_year": year.id,
            "to_year": next_year.id,
            "mapping": {str(grade4.id): grade5.id},
        },
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_librarian_can_read_learners(db, seeded, learner):
    """The librarian needs to look up who is borrowing a book."""
    from rest_framework.test import APIClient

    from apps.accounts.models import Role, User

    user = User.objects.create_user(username="lib", password="x")
    user.roles.add(Role.objects.get(code="librarian"))
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:learners:learner-list")).status_code == 200


@pytest.mark.django_db
def test_anonymous_access_is_refused():
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:learners:learner-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data


# ------------------------------------------------------- audit, 2026-12-04


@pytest.fixture
def grade4b(db):
    from apps.academics.models import ClassSection, Section

    level = ClassSection.objects.filter(class_level__name="Grade 4").first().class_level
    return ClassSection.objects.create(
        class_level=level, section=Section.objects.create(name="B")
    )


def _make(name, admission_no):
    return Learner.objects.create(
        admission_no=admission_no, first_name=name, last_name="Test", gender="male"
    )


@pytest.mark.django_db
def test_two_classes_merging_on_promotion_keep_every_learner(
    admin_client, year, next_year, grade4, grade4b, grade5, seeded
):
    """
    BR-LRN-016. Grade 4 A and Grade 4 B both have a roll number 01 and both
    go into Grade 5 A. Copying both numbers broke the roll-number constraint
    and the whole promotion failed with a server error.
    """
    a = _make("Ana", "ADM90001")
    b = _make("Ben", "ADM90002")
    enrolment_service.enrol(learner=a, academic_year=year, class_section=grade4, roll_no="01")
    enrolment_service.enrol(learner=b, academic_year=year, class_section=grade4b, roll_no="01")

    response = admin_client.post(
        reverse("v1:learners:promote"),
        {
            "from_year": year.id,
            "to_year": next_year.id,
            "mapping": {str(grade4.id): grade5.id, str(grade4b.id): grade5.id},
        },
        format="json",
    )

    assert response.status_code == 200
    assert response.data["promoted"] == 2
    rolls = sorted(
        Enrolment.objects.filter(academic_year=next_year).values_list("roll_no", flat=True)
    )
    assert rolls == ["", "01"]
    assert len(response.data["roll_numbers_cleared"]) == 1


@pytest.mark.django_db
def test_promotion_into_a_class_that_does_not_exist_is_refused(
    admin_client, learner, year, next_year, grade4
):
    """BR-LRN-016. An unknown target class was a server error, not a message."""
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    response = admin_client.post(
        reverse("v1:learners:promote"),
        {"from_year": year.id, "to_year": next_year.id, "mapping": {str(grade4.id): 999999}},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "unknown_class_section"
    assert not Enrolment.objects.filter(academic_year=next_year).exists()


@pytest.mark.django_db
def test_transfer_onto_a_taken_roll_number_is_refused(
    admin_client, year, grade4, grade5, seeded
):
    """BR-LRN-017. A roll-number clash on transfer was a server error."""
    a = _make("Ana", "ADM90001")
    b = _make("Ben", "ADM90002")
    enrolment_service.enrol(learner=a, academic_year=year, class_section=grade5, roll_no="03")
    moving = enrolment_service.enrol(
        learner=b, academic_year=year, class_section=grade4, roll_no="03"
    )
    response = admin_client.post(
        reverse("v1:learners:enrolment-transfer", args=[moving.id]),
        {"class_section": grade5.id},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "roll_no_taken"
    moving.refresh_from_db()
    assert moving.class_section == grade4


@pytest.mark.django_db
def test_deleting_a_learner_closes_their_portal_login(admin_client, seeded):
    """BR-LRN-018. A deleted learner's portal login stayed active."""
    from apps.learners.services import admission_service

    learner = admission_service.admit_learner(
        first_name="Ana", last_name="Test", gender="female", create_login=True
    )
    response = admin_client.delete(reverse("v1:learners:learner-detail", args=[learner.id]))
    assert response.status_code == 204
    learner.user.refresh_from_db()
    assert learner.user.is_active is False
