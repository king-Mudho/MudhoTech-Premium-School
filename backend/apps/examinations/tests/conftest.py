from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import ClassLevel, ClassSection, Section, Subject
from apps.accounts.models import Role, User
from apps.examinations.models import Exam, ExamPaper
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicTerm, AcademicYear, GradeBand, GradeScale


@pytest.fixture
def seeded(db):
    call_command("seed_foundation", verbosity=0)


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4), is_current=True
    )


@pytest.fixture
def term(year):
    return AcademicTerm.objects.create(
        year=year,
        name="Term 1",
        sequence=1,
        start_date=date(2026, 1, 5),
        end_date=date(2026, 4, 2),
    )


@pytest.fixture
def grade4(db):
    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def maths(db):
    return Subject.objects.create(name="MATHEMATICS", code="MATHS")


@pytest.fixture
def english(db):
    return Subject.objects.create(name="ENGLISH", code="ENG")


@pytest.fixture
def scale(db):
    """A ZIMSEC-style scale with no gaps and no overlaps."""
    scale = GradeScale.objects.create(name="ZIMSEC O-Level", is_default=True)
    bands = [
        ("A", 80, 100, "Excellent"),
        ("B", 70, 79.99, "Very good"),
        ("C", 60, 69.99, "Good"),
        ("D", 50, 59.99, "Satisfactory"),
        ("E", 40, 49.99, "Marginal"),
        ("U", 0, 39.99, "Ungraded"),
    ]
    for name, lo, hi, desc in bands:
        GradeBand.objects.create(
            scale=scale,
            name=name,
            mark_from=Decimal(str(lo)),
            mark_to=Decimal(str(hi)),
            description=desc,
        )
    return scale


@pytest.fixture
def exam(year, term):
    return Exam.objects.create(academic_year=year, term=term, name="End of Term 1")


@pytest.fixture
def paper(exam, grade4, maths):
    return ExamPaper.objects.create(
        exam=exam,
        class_section=grade4,
        subject=maths,
        full_marks=Decimal("100.00"),
        pass_marks=Decimal("40.00"),
    )


@pytest.fixture
def paper_out_of_50(exam, grade4, english):
    """A paper NOT out of 100 — this is what BR-EXM-007 turns on."""
    return ExamPaper.objects.create(
        exam=exam,
        class_section=grade4,
        subject=english,
        full_marks=Decimal("50.00"),
        pass_marks=Decimal("20.00"),
    )


@pytest.fixture
def learners(db, seeded):
    return [
        Learner.objects.create(
            admission_no=f"ADM0000{i}",
            first_name=f"Learner{i}",
            last_name="Test",
            gender="female",
        )
        for i in range(1, 4)
    ]


@pytest.fixture
def enrolments(learners, year, grade4):
    return [
        Enrolment.objects.create(
            learner=learner, academic_year=year, class_section=grade4, roll_no=f"0{i}"
        )
        for i, learner in enumerate(learners, start=1)
    ]


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(db, seeded):
    user = User.objects.create_user(username="tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
