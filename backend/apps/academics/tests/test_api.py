"""API behaviour: endpoints, permissions per role, pagination, error contract."""

from datetime import time

import pytest
from django.urls import reverse

from apps.academics.models import ClassLevel, Subject, SubjectAllocation, TimetableSlot


@pytest.mark.django_db
def test_create_class_level_with_sections(admin_client, sections):
    response = admin_client.post(
        reverse("v1:academics:class-level-list"),
        {"name": "Grade 5", "sequence": 5, "section_ids": [s.id for s in sections]},
        format="json",
    )
    assert response.status_code == 201
    assert len(response.data["class_sections"]) == 2


@pytest.mark.django_db
def test_create_class_level_without_sections_is_rejected(admin_client):
    response = admin_client.post(
        reverse("v1:academics:class-level-list"),
        {"name": "Grade 6", "sequence": 6},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "section_ids" in response.data["error"]["details"]


@pytest.mark.django_db
def test_duplicate_class_level_name_is_rejected(admin_client, class_level, sections):
    response = admin_client.post(
        reverse("v1:academics:class-level-list"),
        {"name": "Grade 4", "section_ids": [sections[0].id]},
        format="json",
    )
    assert response.status_code == 400
    assert "name" in response.data["error"]["details"]


@pytest.mark.django_db
def test_delete_class_level_in_use_returns_409(
    admin_client, class_level, class_section, subject, teacher, year
):
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    response = admin_client.delete(
        reverse("v1:academics:class-level-detail", args=[class_level.id])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "class_section_in_use"


@pytest.mark.django_db
def test_delete_section_in_use_returns_409(admin_client, class_level, sections):
    response = admin_client.delete(
        reverse("v1:academics:section-detail", args=[sections[0].id])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "section_in_use"


@pytest.mark.django_db
def test_delete_subject_in_use_returns_409(
    admin_client, class_section, subject, teacher, year
):
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    response = admin_client.delete(
        reverse("v1:academics:subject-detail", args=[subject.id])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "subject_in_use"


@pytest.mark.django_db
def test_subject_code_is_upper_cased(admin_client):
    response = admin_client.post(
        reverse("v1:academics:subject-list"),
        {"name": "GEOGRAPHY", "code": " geo ", "subject_type": "theory"},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["code"] == "GEO"


@pytest.mark.django_db
def test_lists_are_paginated(admin_client, class_level):
    response = admin_client.get(reverse("v1:academics:class-level-list"))
    assert response.status_code == 200
    for key in ("count", "page", "page_size", "total_pages", "results"):
        assert key in response.data


@pytest.mark.django_db
def test_class_levels_can_be_searched_and_ordered(admin_client, sections):
    ClassLevel.objects.create(name="Grade 10", sequence=10)
    ClassLevel.objects.create(name="Grade 2", sequence=2)

    search = admin_client.get(reverse("v1:academics:class-level-list"), {"search": "10"})
    assert search.data["count"] == 1

    ordered = admin_client.get(
        reverse("v1:academics:class-level-list"), {"ordering": "sequence"}
    )
    assert [c["name"] for c in ordered.data["results"]] == ["Grade 2", "Grade 10"]


# ------------------------------------------------------------------ timetable


@pytest.fixture
def allocation(class_section, subject, teacher, year):
    return SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )


@pytest.mark.django_db
def test_create_timetable_slot(admin_client, allocation):
    response = admin_client.post(
        reverse("v1:academics:timetable-slot-list"),
        {
            "allocation": allocation.id,
            "day_of_week": 1,
            "start_time": "08:00",
            "end_time": "09:00",
            "room": "R1",
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["day_name"] == "Monday"


@pytest.mark.django_db
def test_timetable_clash_returns_409_with_a_useful_message(
    admin_client, allocation, class_level, teacher, year
):
    TimetableSlot.objects.create(
        allocation=allocation,
        day_of_week=1,
        start_time=time(8, 0),
        end_time=time(9, 0),
        room="R1",
    )
    other = SubjectAllocation.objects.create(
        academic_year=year,
        class_section=class_level.class_sections.last(),
        subject=Subject.objects.create(name="HISTORY", code="HIS"),
        teacher=teacher,
    )
    response = admin_client.post(
        reverse("v1:academics:timetable-slot-list"),
        {
            "allocation": other.id,
            "day_of_week": 1,
            "start_time": "08:30",
            "end_time": "09:30",
            "room": "R7",
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "teacher_busy"
    assert "Tendai Moyo" in response.data["error"]["message"]


@pytest.mark.django_db
def test_inverted_times_rejected_by_the_api(admin_client, allocation):
    response = admin_client.post(
        reverse("v1:academics:timetable-slot-list"),
        {
            "allocation": allocation.id,
            "day_of_week": 1,
            "start_time": "10:00",
            "end_time": "09:00",
        },
        format="json",
    )
    assert response.status_code == 400
    assert "end_time" in response.data["error"]["details"]


@pytest.mark.django_db
def test_class_week_endpoint(admin_client, allocation, class_section, year):
    TimetableSlot.objects.create(
        allocation=allocation, day_of_week=2, start_time=time(9, 0), end_time=time(10, 0)
    )
    response = admin_client.get(
        reverse("v1:academics:timetable-slot-class-week"),
        {"class_section": class_section.id, "academic_year": year.id},
    )
    assert response.status_code == 200
    assert len(response.data) == 1


@pytest.mark.django_db
def test_class_week_requires_parameters(admin_client):
    response = admin_client.get(reverse("v1:academics:timetable-slot-class-week"))
    assert response.status_code == 400
    assert response.data["error"]["code"] == "missing_parameter"


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_teacher_cannot_create_a_class_level(teacher_client, sections):
    """Teachers read the structure; they do not define it."""
    response = teacher_client.post(
        reverse("v1:academics:class-level-list"),
        {"name": "Grade 9", "section_ids": [sections[0].id]},
        format="json",
    )
    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"


@pytest.mark.django_db
def test_teacher_can_read_subjects(teacher_client, subject):
    response = teacher_client.get(reverse("v1:academics:subject-list"))
    assert response.status_code == 200


@pytest.mark.django_db
def test_cashier_cannot_read_academics(db, seeded, subject):
    from rest_framework.test import APIClient

    from apps.accounts.models import Role, User

    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get(reverse("v1:academics:subject-list"))
    assert response.status_code == 403


@pytest.mark.django_db
def test_anonymous_access_is_refused(class_level):
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:academics:class-level-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data


@pytest.mark.django_db
def test_mine_filter_scopes_class_sections_for_a_teacher(
    teacher_client, class_section, subject, teacher, year
):
    """BR-ACAD-009 through the API."""
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    # A teacher can list the structure...
    unscoped = teacher_client.get(reverse("v1:academics:class-section-list"))
    assert unscoped.status_code == 200
    assert unscoped.data["count"] == 2

    # ...and `mine=true` narrows it to the ones they actually teach.
    response = teacher_client.get(
        reverse("v1:academics:class-section-list"), {"mine": "true"}
    )
    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["id"] == class_section.id


@pytest.mark.django_db
def test_summary_endpoint(admin_client, class_level, subject):
    response = admin_client.get(reverse("v1:academics:summary"))
    assert response.status_code == 200
    assert response.data["class_levels"] == 1
    assert response.data["class_sections"] == 2
    assert response.data["subjects"] == 1
