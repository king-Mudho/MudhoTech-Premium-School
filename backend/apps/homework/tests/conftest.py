from datetime import date, timedelta

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import (
    ClassLevel,
    ClassSection,
    Section,
    Subject,
    SubjectAllocation,
)
from apps.accounts.models import Role, User
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicYear
from apps.staff.services import staff_service


@pytest.fixture
def seeded(db):
    call_command("seed_foundation", verbosity=0)


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4), is_current=True
    )


@pytest.fixture
def last_year(db):
    return AcademicYear.objects.create(
        name="2025", start_date=date(2025, 1, 6), end_date=date(2025, 12, 5)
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
def shona(db):
    return Subject.objects.create(name="SHONA", code="SHN")


@pytest.fixture
def teacher(db, seeded):
    return staff_service.onboard_staff(first_name="Tendai", last_name="Moyo")


@pytest.fixture
def allocation(year, grade4, maths, teacher):
    return SubjectAllocation.objects.create(
        academic_year=year, class_section=grade4, subject=maths, teacher=teacher.user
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
def homework(year, grade4, maths, teacher, allocation):
    from apps.homework.services import homework_service

    return homework_service.assign_homework(
        academic_year=year,
        class_section=grade4,
        subject=maths,
        title="Fractions worksheet",
        due_on=date.today() + timedelta(days=3),
        assigned_by=teacher,
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(db, seeded, teacher):
    teacher.user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=teacher.user)
    return client
