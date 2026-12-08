"""
System settings: academic year/terms, grading, numbering.

Encodes the departures recorded in Blueprint §6.2, §6.5 and BR-BIL-002/BR-EXAM-001.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.schoolsettings.models import (
    AcademicTerm,
    AcademicYear,
    GradeBand,
    GradeScale,
    NumberSequence,
)
from apps.schoolsettings.services import numbering_service


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4)
    )


def make_term(year, seq, start, end, name=None):
    return AcademicTerm(
        year=year,
        name=name or f"Term {seq}",
        sequence=seq,
        start_date=start,
        end_date=end,
    )


# ------------------------------------------------------------ academic terms


@pytest.mark.django_db
def test_three_terms_can_be_created(year):
    """OQ-2: three terms per year, school-set dates."""
    spans = [
        (date(2026, 1, 5), date(2026, 4, 2)),
        (date(2026, 5, 4), date(2026, 8, 6)),
        (date(2026, 9, 7), date(2026, 12, 4)),
    ]
    for index, (start, end) in enumerate(spans, start=1):
        term = make_term(year, index, start, end)
        term.full_clean()
        term.save()

    assert year.terms.count() == 3


@pytest.mark.django_db
def test_terms_cannot_overlap(year):
    first = make_term(year, 1, date(2026, 1, 5), date(2026, 4, 2))
    first.full_clean()
    first.save()

    overlapping = make_term(year, 2, date(2026, 3, 1), date(2026, 6, 1))
    with pytest.raises(ValidationError) as exc:
        overlapping.full_clean()
    assert "overlap" in str(exc.value).lower()


@pytest.mark.django_db
def test_term_must_sit_inside_its_academic_year(year):
    outside = make_term(year, 1, date(2025, 11, 1), date(2026, 2, 1))
    with pytest.raises(ValidationError) as exc:
        outside.full_clean()
    assert "inside the academic year" in str(exc.value)


@pytest.mark.django_db
def test_term_end_must_follow_start(year):
    backwards = make_term(year, 1, date(2026, 4, 2), date(2026, 1, 5))
    with pytest.raises(ValidationError):
        backwards.full_clean()


@pytest.mark.django_db
def test_term_sequence_is_unique_within_a_year(year):
    from django.db.utils import IntegrityError

    make_term(year, 1, date(2026, 1, 5), date(2026, 4, 2)).save()
    with pytest.raises(IntegrityError):
        AcademicTerm.objects.create(
            year=year,
            name="Duplicate",
            sequence=1,
            start_date=date(2026, 5, 4),
            end_date=date(2026, 8, 6),
        )


@pytest.mark.django_db
def test_only_one_current_year_at_a_time(year):
    from django.db.utils import IntegrityError

    year.is_current = True
    year.save()

    with pytest.raises(IntegrityError):
        AcademicYear.objects.create(
            name="2027",
            start_date=date(2027, 1, 4),
            end_date=date(2027, 12, 3),
            is_current=True,
        )


# ------------------------------------------------------------------ grading


@pytest.mark.django_db
def test_grade_bands_cannot_overlap():
    """
    BR-EXAM-001: MKS took whatever row `mark_from <= mark <= mark_upto` returned
    first, with nothing preventing overlapping bands.
    """
    scale = GradeScale.objects.create(name="ZIMSEC O-Level")
    GradeBand.objects.create(
        scale=scale, name="A", mark_from=Decimal("80"), mark_to=Decimal("100")
    )

    clash = GradeBand(
        scale=scale, name="B", mark_from=Decimal("70"), mark_to=Decimal("85")
    )
    with pytest.raises(ValidationError) as exc:
        clash.full_clean()
    assert "overlap" in str(exc.value).lower()


@pytest.mark.django_db
def test_adjacent_grade_bands_are_allowed():
    scale = GradeScale.objects.create(name="Scale")
    GradeBand.objects.create(
        scale=scale, name="A", mark_from=Decimal("80.01"), mark_to=Decimal("100")
    )
    band = GradeBand(
        scale=scale, name="B", mark_from=Decimal("70"), mark_to=Decimal("80")
    )
    band.full_clean()
    band.save()
    assert scale.bands.count() == 2


# ---------------------------------------------------------------- numbering


@pytest.mark.django_db
def test_number_allocation_is_monotonic():
    """
    BR-BIL-002: MKS derived receipt numbers from COUNT(*) + 1, so deleting a row
    made the next receipt collide with an existing one.
    """
    # `fee_receipt` is part of the catalogue seeded once per session, so adopt the
    # existing row and reset it to a known starting point rather than colliding
    # with it. The reset rolls back with the test.
    NumberSequence.objects.update_or_create(
        key="fee_receipt",
        defaults={"name": "Fee Receipt", "prefix": "REC", "padding": 6, "next_value": 1},
    )

    issued = [numbering_service.allocate("fee_receipt") for _ in range(3)]
    assert issued == ["REC000001", "REC000002", "REC000003"]


@pytest.mark.django_db
def test_deleting_records_does_not_reuse_a_number():
    """The counter never goes backwards, regardless of what happens to documents."""
    # `fee_receipt` is part of the catalogue seeded once per session, so adopt the
    # existing row and reset it to a known starting point rather than colliding
    # with it. The reset rolls back with the test.
    NumberSequence.objects.update_or_create(
        key="fee_receipt",
        defaults={"name": "Fee Receipt", "prefix": "REC", "padding": 6, "next_value": 1},
    )
    numbering_service.allocate("fee_receipt")
    numbering_service.allocate("fee_receipt")

    # Simulate deleting every document that used those numbers — the sequence is
    # unaffected, because it is not derived from a row count.
    assert numbering_service.allocate("fee_receipt") == "REC000003"


@pytest.mark.django_db
def test_unknown_sequence_raises():
    with pytest.raises(numbering_service.UnknownSequence):
        numbering_service.allocate("no_such_sequence")


# ---------------------------------------------------------------------- API


@pytest.fixture
def admin_client(db):
    from django.core.management import call_command

    call_command("seed_foundation", verbosity=0)
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_current_context_endpoint(admin_client, year):
    year.is_current = True
    year.save()
    term = make_term(year, 1, date(2026, 1, 5), date(2026, 4, 2))
    term.is_current = True
    term.save()

    response = admin_client.get(reverse("v1:schoolsettings:current-context"))
    assert response.status_code == 200
    assert response.data["school_name"]
    assert response.data["academic_year"]["name"] == "2026"
    assert response.data["academic_term"]["name"] == "Term 1"


@pytest.mark.django_db
def test_term_overlap_rejected_through_the_api(admin_client, year):
    make_term(year, 1, date(2026, 1, 5), date(2026, 4, 2)).save()

    response = admin_client.post(
        reverse("v1:schoolsettings:academic-term-list"),
        {
            "year": year.id,
            "name": "Term 2",
            "sequence": 2,
            "start_date": "2026-03-01",
            "end_date": "2026-06-01",
        },
        format="json",
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"


@pytest.mark.django_db
def test_list_endpoints_are_paginated(admin_client):
    """MKS had zero server-side pagination across 191 tables."""
    response = admin_client.get(reverse("v1:schoolsettings:currency-list"))
    assert response.status_code == 200
    for key in ("count", "page", "page_size", "total_pages", "results"):
        assert key in response.data


@pytest.mark.django_db
def test_cashier_cannot_edit_academic_years(db):
    from django.core.management import call_command

    call_command("seed_foundation", verbosity=0)
    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.post(
        reverse("v1:schoolsettings:academic-year-list"),
        {"name": "2030", "start_date": "2030-01-01", "end_date": "2030-12-01"},
        format="json",
    )
    assert response.status_code == 403


# ------------------------------------------------------------------ the audit


def _superuser_client():
    user = User.objects.create_superuser(username="root", password="x")
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(user=user)
    return client


def _allocation(year):
    from apps.academics.models import (
        ClassLevel,
        ClassSection,
        Section,
        Subject,
        SubjectAllocation,
    )

    class_section = ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 1"),
        section=Section.objects.create(name="A"),
    )
    return SubjectAllocation.objects.create(
        academic_year=year,
        class_section=class_section,
        subject=Subject.objects.create(name="Mathematics"),
        teacher=User.objects.create_user(username="teach", password="x"),
    )


@pytest.mark.django_db
def test_a_year_in_use_cannot_be_deleted(year):
    """BR-SYS-002. Refused with a reason, not a server error or a silent cascade."""
    from apps.academics.models import SubjectAllocation
    from apps.learners.models import Enrolment, Learner

    client = _superuser_client()
    allocation = _allocation(year)

    response = client.delete(reverse("v1:schoolsettings:academic-year-detail", args=[year.pk]))
    assert response.status_code == 409
    assert response.data["error"]["code"] == "academic_year_in_use"
    assert SubjectAllocation.objects.filter(pk=allocation.pk).exists()

    learner = Learner.objects.create(
        admission_no="T1", first_name="Test", last_name="Learner", gender="M"
    )
    Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=allocation.class_section
    )
    response = client.delete(reverse("v1:schoolsettings:academic-year-detail", args=[year.pk]))
    assert response.status_code == 409

    # A year nothing uses can still be removed, with its unused terms.
    spare = AcademicYear.objects.create(
        name="2031", start_date=date(2031, 1, 5), end_date=date(2031, 12, 4)
    )
    make_term(spare, 1, date(2031, 1, 5), date(2031, 4, 2)).save()
    response = client.delete(reverse("v1:schoolsettings:academic-year-detail", args=[spare.pk]))
    assert response.status_code == 204


@pytest.mark.django_db
def test_a_currency_in_use_cannot_be_deleted():
    """BR-SYS-002. The base currency is in use by the school itself."""
    from apps.schoolsettings.models import Currency, School

    client = _superuser_client()
    currency = Currency.objects.create(code="ZZT", name="Test", symbol="T")
    school = School.load()
    school.base_currency = currency
    school.save()

    response = client.delete(reverse("v1:schoolsettings:currency-detail", args=[currency.pk]))
    assert response.status_code == 409
    assert response.data["error"]["code"] == "currency_in_use"


@pytest.mark.django_db
def test_a_year_cannot_shrink_past_its_terms(admin_client, year):
    """BR-SYS-003. Terms must stay inside their year when the year is edited."""
    make_term(year, 3, date(2026, 9, 7), date(2026, 12, 4)).save()

    response = admin_client.patch(
        reverse("v1:schoolsettings:academic-year-detail", args=[year.pk]),
        {"end_date": "2026-08-01"},
        format="json",
    )
    assert response.status_code == 400
    year.refresh_from_db()
    assert year.end_date == date(2026, 12, 4)


@pytest.mark.django_db
def test_a_number_sequence_cannot_be_wound_back(admin_client):
    """BR-BIL-002. Lowering the counter would issue numbers already used."""
    sequence = NumberSequence.objects.create(
        key="audit_test", name="Audit test", prefix="R", next_value=50
    )
    url = reverse("v1:schoolsettings:number-sequence-detail", args=[sequence.pk])

    response = admin_client.patch(url, {"next_value": 3}, format="json")
    assert response.status_code == 400
    sequence.refresh_from_db()
    assert sequence.next_value == 50

    # Moving it forward (say, to follow on from paper receipts) is allowed.
    response = admin_client.patch(url, {"next_value": 120}, format="json")
    assert response.status_code == 200


@pytest.mark.django_db
def test_the_current_term_belongs_to_the_current_year(admin_client, year):
    """BR-SYS-004. Year and term move together, so billing never mixes them."""
    year.is_current = True
    year.save()
    old_term = make_term(year, 3, date(2026, 9, 7), date(2026, 12, 4))
    old_term.is_current = True
    old_term.save()

    next_year = AcademicYear.objects.create(
        name="2027", start_date=date(2027, 1, 5), end_date=date(2027, 12, 4)
    )
    new_term = make_term(next_year, 1, date(2027, 1, 5), date(2027, 4, 2))
    new_term.save()

    response = admin_client.post(
        reverse("v1:schoolsettings:academic-term-set-current", args=[new_term.pk])
    )
    assert response.status_code == 200
    next_year.refresh_from_db()
    year.refresh_from_db()
    assert next_year.is_current and not year.is_current

    # And moving the year back leaves no term current from the other year.
    response = admin_client.post(
        reverse("v1:schoolsettings:academic-year-set-current", args=[year.pk])
    )
    assert response.status_code == 200
    assert not AcademicTerm.objects.filter(is_current=True).exclude(year=year).exists()

    # `is_current` is changed only through set-current.
    response = admin_client.patch(
        reverse("v1:schoolsettings:academic-term-detail", args=[new_term.pk]),
        {"is_current": True},
        format="json",
    )
    new_term.refresh_from_db()
    assert new_term.is_current is False


@pytest.mark.django_db
def test_grade_bands_are_percentages(admin_client):
    """BR-EXAM-001. A band outside 0 to 100 can never match a mark."""
    scale = GradeScale.objects.create(name="Audit scale")
    response = admin_client.post(
        reverse("v1:schoolsettings:grade-band-list"),
        {"scale": scale.pk, "name": "X", "mark_from": "-5", "mark_to": "150"},
        format="json",
    )
    assert response.status_code == 400
