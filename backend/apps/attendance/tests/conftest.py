from datetime import date, timedelta

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import ClassLevel, ClassSection, Section
from apps.accounts.models import Role, User
from apps.attendance.models import AttendanceType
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
def grade4(db):
    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def grade5(db):
    level = ClassLevel.objects.create(name="Grade 5", sequence=5)
    section = Section.objects.get_or_create(name="B")[0]
    return ClassSection.objects.create(class_level=level, section=section)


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
            learner=learner,
            academic_year=year,
            class_section=grade4,
            roll_no=f"0{i}",
        )
        for i, learner in enumerate(learners, start=1)
    ]


@pytest.fixture
def types(seeded):
    return {t.code: t for t in AttendanceType.objects.all()}


@pytest.fixture
def today():
    return date.today()


@pytest.fixture
def yesterday():
    return date.today() - timedelta(days=1)


@pytest.fixture
def staff_member(db, seeded):
    return staff_service.onboard_staff(first_name="Tendai", last_name="Moyo")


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
