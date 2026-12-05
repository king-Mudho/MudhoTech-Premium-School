"""Breakdowns by grade and class — BR-BI-006 to BR-BI-008, and D-026."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.analytics.services import breakdown_service, kpi_service

URL = "v1:analytics:breakdown"
PERIOD = {"date_from": "2026-01-01", "date_to": "2026-12-31"}


def _get(client, **params):
    return client.get(reverse(URL), {**PERIOD, **params})


@pytest.fixture
def grade4b(grade4):
    from apps.academics.models import ClassSection, Section

    return ClassSection.objects.create(
        class_level=grade4.class_level, section=Section.objects.create(name="C")
    )


@pytest.fixture
def raise_invoice(db, year):
    """`raise_invoice(enrolment, amount)` through the real billing service."""
    from apps.billing.models import FeeStructure, FeeStructureLine, FeeType
    from apps.billing.services import invoicing_service
    from apps.schoolsettings.models import AcademicTerm

    term = AcademicTerm.objects.create(
        year=year, name="Term 1", sequence=1,
        start_date=date(2026, 1, 5), end_date=date(2026, 4, 2),
    )
    fee = FeeType.objects.create(name="Tuition", code="TUI")
    counter = {"n": 0}

    def _raise(enrolment, amount):
        counter["n"] += 1
        structure = FeeStructure.objects.create(
            academic_year=year, term=term, name=f"Fees {counter['n']}"
        )
        FeeStructureLine.objects.create(structure=structure, fee_type=fee, amount=Decimal(amount))
        return invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)

    return _raise


def _pay(enrolment, invoice, amount):
    from apps.billing.services import payment_service

    return payment_service.receive_payment(
        learner=enrolment.learner,
        amount=Decimal(amount),
        received_on=date(2026, 3, 10),
        allocations=[{"invoice": invoice.pk, "amount": Decimal(amount)}],
    )


# ------------------------------------------------------------------ D-026


@pytest.mark.django_db
def test_outstanding_counts_an_invoice_once_however_many_payments(
    admin_user, year, make_learner, raise_invoice
):
    """
    D-026. The headline summed invoice totals across a join to their
    allocations, so an invoice paid in two parts was billed twice: 300
    invoiced, 100 + 50 paid read as 450 outstanding instead of 150.
    """
    enrolment = make_learner()
    invoice = raise_invoice(enrolment, "300")
    _pay(enrolment, invoice, "100")
    _pay(enrolment, invoice, "50")

    kpis = {k["key"]: k for k in kpi_service.dashboard(admin_user)["kpis"]}
    assert kpis["outstanding"]["value"] == Decimal("150")


# --------------------------------------------------------------- levels


@pytest.mark.django_db
def test_enrolment_by_grade_lists_every_grade(admin_client, year, make_learner, grade4, grade5):
    """BR-BI-006. Grade 5 has nobody and still appears, at zero."""
    make_learner()
    make_learner()

    response = _get(admin_client, measure="enrolment", level="grade")

    assert response.status_code == 200
    rows = {row["label"]: row for row in response.data["groups"]}
    assert rows["Grade 4"]["learners"] == 2
    assert rows["Grade 4"]["female"] == 2
    assert rows["Grade 5"]["learners"] == 0
    assert response.data["composition"][0] == {"key": "female", "label": "Female", "value": 2}


@pytest.mark.django_db
def test_class_level_lists_the_classes_of_one_grade(
    admin_client, year, make_learner, grade4, grade4b, grade5
):
    make_learner(class_section=grade4)
    make_learner(class_section=grade4b)
    make_learner(class_section=grade5)

    response = _get(admin_client, measure="enrolment", level="class", grade=grade4.class_level_id)

    assert response.status_code == 200
    assert response.data["grade_label"] == "Grade 4"
    assert [row["label"] for row in response.data["groups"]] == ["Grade 4 A", "Grade 4 C"]
    assert [row["learners"] for row in response.data["groups"]] == [1, 1]


@pytest.mark.django_db
def test_school_level_is_one_row_for_the_whole_school(admin_client, year, make_learner, grade5):
    make_learner()
    make_learner(class_section=grade5)

    response = _get(admin_client, measure="enrolment", level="school")

    assert [(row["label"], row["learners"]) for row in response.data["groups"]] == [
        ("Whole school", 2)
    ]


@pytest.mark.django_db
def test_attendance_rate_per_grade_and_none_without_registers(
    admin_client, year, make_learner, mark_attendance, grade5
):
    """BR-BI-007. A grade with no registers is None, not 0%."""
    mark_attendance(make_learner(), present=8, absent=2)

    response = _get(admin_client, measure="attendance", level="grade")

    rows = {row["label"]: row for row in response.data["groups"]}
    assert rows["Grade 4"]["attendance_rate"] == 80.0
    assert rows["Grade 5"]["attendance_rate"] is None
    assert sum(part["value"] for part in response.data["composition"]) == 10


@pytest.mark.django_db
def test_results_average_and_score_bands(admin_client, year, make_learner, record_mark):
    record_mark(make_learner(), 90)
    record_mark(make_learner(), 30)

    response = _get(admin_client, measure="results", level="grade")

    rows = {row["label"]: row for row in response.data["groups"]}
    assert rows["Grade 4"]["average_score"] == 60.0
    bands = {part["key"]: part["value"] for part in response.data["composition"]}
    assert bands == {"below_40": 1, "from_40": 0, "from_60": 0, "from_80": 1}


@pytest.mark.django_db
def test_fees_by_class_count_each_invoice_once(
    admin_client, year, make_learner, raise_invoice, grade5
):
    a = make_learner()
    b = make_learner(class_section=grade5)
    invoice = raise_invoice(a, "300")
    _pay(a, invoice, "100")
    _pay(a, invoice, "50")
    raise_invoice(b, "200")

    response = _get(admin_client, measure="fees", level="grade")

    rows = {row["label"]: row for row in response.data["groups"]}
    assert Decimal(rows["Grade 4"]["outstanding"]) == Decimal("150")
    assert Decimal(rows["Grade 4"]["billed"]) == Decimal("300")
    assert Decimal(rows["Grade 5"]["outstanding"]) == Decimal("200")
    statuses = {part["key"]: part["value"] for part in response.data["composition"]}
    assert statuses == {"issued": 1, "part_paid": 1}


@pytest.mark.django_db
def test_breakdown_csv(admin_client, year, make_learner):
    make_learner()
    response = _get(admin_client, measure="enrolment", level="grade", export="csv")
    assert response.status_code == 200
    lines = response.content.decode().strip().splitlines()
    assert lines[0] == "Group,Learners,Female,Male,Other"
    assert lines[1].startswith("Grade 4,1,1,0,0")


# ------------------------------------------------------------- refusals


@pytest.mark.django_db
def test_breakdown_refuses_bad_input(admin_client, year):
    assert _get(admin_client, measure="nope").data["error"]["code"] == "unknown_measure"
    assert _get(admin_client, measure="enrolment", level="row").data["error"]["code"] == "unknown_level"
    assert (
        _get(admin_client, measure="enrolment", level="class", grade=999999).data["error"]["code"]
        == "unknown_grade"
    )
    backwards = admin_client.get(
        reverse(URL), {"measure": "enrolment", "date_from": "2026-12-31", "date_to": "2026-01-01"}
    )
    assert backwards.data["error"]["code"] == "range_backwards"


@pytest.mark.django_db
def test_the_bi_grant_alone_breaks_nothing_down(bi_only_client, year, make_learner):
    """BR-BI-008. `reporting.bi` is not a back door to the fee ledger."""
    make_learner()
    assert _get(bi_only_client, measure="fees").status_code == 403
    measures = bi_only_client.get(reverse("v1:analytics:breakdown-measures"))
    assert measures.status_code == 200
    assert measures.data["measures"] == []


@pytest.mark.django_db
def test_a_teacher_cannot_open_breakdowns(teacher_client, year):
    assert _get(teacher_client, measure="enrolment").status_code == 403


@pytest.mark.django_db
def test_measures_list_for_an_administrator(admin_client, year, grade4):
    response = admin_client.get(reverse("v1:analytics:breakdown-measures"))
    keys = [m["key"] for m in response.data["measures"]]
    assert keys == list(breakdown_service.MEASURES)
    assert response.data["grades"] == [{"id": grade4.class_level_id, "label": "Grade 4"}]
