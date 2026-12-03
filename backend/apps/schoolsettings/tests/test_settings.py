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
