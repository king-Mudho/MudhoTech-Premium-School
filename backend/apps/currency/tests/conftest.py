from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.currency.models import ExchangeRate
from apps.schoolsettings.models import Currency


@pytest.fixture
def usd(db):
    """The base currency, matching the live MKS deployment (Zimbabwe, USD home)."""
    Currency.objects.filter(is_base=True).exclude(code="USD").update(is_base=False)
    obj, _ = Currency.objects.update_or_create(
        code="USD",
        defaults={
            "name": "United States Dollar",
            "symbol": "$",
            "decimal_places": 2,
            "is_base": True,
            "is_active": True,
        },
    )
    return obj


@pytest.fixture
def zar(usd):
    obj, _ = Currency.objects.update_or_create(
        code="ZAR",
        defaults={
            "name": "South African Rand",
            "symbol": "R",
            "decimal_places": 2,
            "is_base": False,
            "is_active": True,
        },
    )
    return obj


@pytest.fixture
def zwl(usd):
    obj, _ = Currency.objects.update_or_create(
        code="ZWL",
        defaults={
            "name": "Zimbabwe Dollar",
            "symbol": "Z$",
            "decimal_places": 2,
            "is_base": False,
            "is_active": True,
        },
    )
    return obj


@pytest.fixture
def zar_rate(zar):
    """18 ZAR to 1 USD — the exact rate in the legacy `bank_rates` dump."""
    return ExchangeRate.objects.create(
        currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1)
    )


@pytest.fixture
def zwl_rate(zwl):
    """2000 ZWL to 1 USD — legacy's RTGS rate."""
    return ExchangeRate.objects.create(
        currency=zwl, rate=Decimal("2000"), effective_from=date(2026, 1, 1)
    )


# ---------------------------------------------------------------------------
# Billing fixtures, for the cross-module tests in test_billing_integration.py.
# pytest fixtures do not cross conftest directories, so the minimum needed to
# raise one invoice for one learner is rebuilt here rather than imported.
# ---------------------------------------------------------------------------


@pytest.fixture
def year(db):
    from apps.schoolsettings.models import AcademicYear

    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4), is_current=True
    )


@pytest.fixture
def term1(year):
    from apps.schoolsettings.models import AcademicTerm

    return AcademicTerm.objects.create(
        year=year,
        name="Term 1",
        sequence=1,
        start_date=date(2026, 1, 5),
        end_date=date(2026, 4, 2),
    )


@pytest.fixture
def grade4(db):
    from apps.academics.models import ClassLevel, ClassSection, Section

    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def learner(db, seeded):
    from apps.learners.models import Learner

    return Learner.objects.create(
        admission_no="ADM00001",
        first_name="Tanaka",
        last_name="Chikwati",
        gender="female",
        date_of_birth=date(2016, 4, 2),
    )


@pytest.fixture
def enrolment(learner, year, grade4):
    from apps.learners.models import Enrolment

    return Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def structure(year, term1):
    """Tuition 300 + Levy 50 = 350, in the base currency."""
    from apps.billing.models import FeeStructure, FeeStructureLine, FeeType

    fs = FeeStructure.objects.create(academic_year=year, term=term1, name="Term 1 Fees")
    for name, code, amount in [("Tuition", "TUI", "300"), ("Levy", "LEVY", "50")]:
        fee_type = FeeType.objects.create(name=name, code=code)
        FeeStructureLine.objects.create(
            structure=fs, fee_type=fee_type, amount=Decimal(amount)
        )
    return fs


@pytest.fixture
def invoice(enrolment, structure, seeded):
    from apps.billing.services import invoicing_service

    return invoicing_service.raise_invoice(enrolment=enrolment, structure=structure)


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def accountant_client(db, seeded):
    user = User.objects.create_user(username="acc", password="x")
    user.roles.add(Role.objects.get(code="accountant"))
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
