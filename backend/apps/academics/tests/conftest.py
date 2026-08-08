from datetime import date

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.academics.models import ClassLevel, ClassSection, Section, Subject
from apps.accounts.models import Role, User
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
def sections(db):
    return [
        Section.objects.create(name="A"),
        Section.objects.create(name="B"),
    ]


@pytest.fixture
def class_level(db, sections):
    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    for section in sections:
        ClassSection.objects.create(class_level=level, section=section)
    return level


@pytest.fixture
def class_section(class_level):
    return class_level.class_sections.first()


@pytest.fixture
def subject(db):
    return Subject.objects.create(name="MATHEMATICS", code="MATHS")


@pytest.fixture
def teacher(db, seeded):
    user = User.objects.create_user(
        username="t.moyo", password="x", first_name="Tendai", last_name="Moyo"
    )
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def other_teacher(db, seeded):
    user = User.objects.create_user(
        username="r.sibanda", password="x", first_name="Rutendo", last_name="Sibanda"
    )
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(teacher):
    client = APIClient()
    client.force_authenticate(user=teacher)
    return client
