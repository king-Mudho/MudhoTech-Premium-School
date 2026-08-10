from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.academics.models import ClassLevel, ClassSection, Section
from apps.accounts.models import Role, User
from apps.billing.models import (
    Discount,
    FeeStructure,
    FeeStructureLine,
    FeeType,
)
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicTerm, AcademicYear


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4), is_current=True
    )


@pytest.fixture
def term1(year):
    return AcademicTerm.objects.create(
        year=year, name="Term 1", sequence=1,
        start_date=date(2026, 1, 5), end_date=date(2026, 4, 2),
    )


@pytest.fixture
def term2(year):
    return AcademicTerm.objects.create(
        year=year, name="Term 2", sequence=2,
        start_date=date(2026, 5, 4), end_date=date(2026, 8, 6),
    )


@pytest.fixture
def grade4(db):
    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def tuition(db):
    return FeeType.objects.create(name="Tuition", code="TUI")


@pytest.fixture
def levy(db):
    return FeeType.objects.create(name="Development Levy", code="LEVY")


@pytest.fixture
def structure(year, term1, tuition, levy):
    """Tuition 300 + Levy 50 = 350."""
    fs = FeeStructure.objects.create(
        academic_year=year, term=term1, name="Term 1 Fees"
    )
    FeeStructureLine.objects.create(structure=fs, fee_type=tuition, amount=Decimal("300"))
    FeeStructureLine.objects.create(structure=fs, fee_type=levy, amount=Decimal("50"))
    return fs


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
def learner(learners):
    return learners[0]


@pytest.fixture
def enrolments(learners, year, grade4):
    return [
        Enrolment.objects.create(
            learner=l, academic_year=year, class_section=grade4, roll_no=f"0{i}"
        )
        for i, l in enumerate(learners, start=1)
    ]


@pytest.fixture
def enrolment(enrolments):
    return enrolments[0]


@pytest.fixture
def invoice(enrolment, structure, seeded):
    from apps.billing.services import invoicing_service

    return invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)


@pytest.fixture
def fixed_discount(year):
    return Discount.objects.create(
        academic_year=year, name="Staff child", kind="fixed", value=Decimal("50")
    )


@pytest.fixture
def percent_discount(year):
    return Discount.objects.create(
        academic_year=year, name="Sibling 10%", kind="percent", value=Decimal("10")
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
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
