from datetime import date

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import ClassLevel, ClassSection, Section
from apps.accounts.models import Role, User
from apps.learners.models import Guardian, Learner
from apps.schoolsettings.models import AcademicYear


@pytest.fixture
def seeded(db):
    call_command("seed_foundation", verbosity=0)


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4), is_current=True
    )


@pytest.fixture
def next_year(db):
    return AcademicYear.objects.create(
        name="2027", start_date=date(2027, 1, 4), end_date=date(2027, 12, 3)
    )


@pytest.fixture
def grade4(db):
    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def grade5(db):
    level = ClassLevel.objects.create(name="Grade 5", sequence=5)
    section = Section.objects.get_or_create(name="A")[0]
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def learner(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00001",
        first_name="Tanaka",
        last_name="Chikwati",
        gender="female",
        date_of_birth=date(2016, 4, 2),
    )


@pytest.fixture
def guardian(db):
    return Guardian.objects.create(
        first_name="Rudo", last_name="Chikwati", phone="0771234567"
    )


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
