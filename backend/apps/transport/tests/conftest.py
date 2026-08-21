from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicTerm, AcademicYear
from apps.transport.models import Route


@pytest.fixture
def year(db, seeded):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4),
        is_current=True,
    )


@pytest.fixture
def term1(year):
    return AcademicTerm.objects.create(
        year=year, name="Term 1", sequence=1,
        start_date=date(2026, 1, 5), end_date=date(2026, 4, 2),
    )


@pytest.fixture
def grade4(db, seeded):
    from apps.academics.models import ClassLevel, ClassSection, Section

    level = ClassLevel.objects.create(name="Grade 4", sequence=4)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def majuru(db, seeded):
    """A real route from the legacy data — fare 34.00, stored as a float there."""
    return Route.objects.create(
        code="MAJ1", title="Majuru 1", fare=Decimal("34.00"), distance_km=18
    )


@pytest.fixture
def chitungwiza(db, seeded):
    return Route.objects.create(
        code="CHI1", title="Chitungwiza 1", fare=Decimal("28.50"), distance_km=25
    )


@pytest.fixture
def bus(db, seeded):
    from apps.fleet.services import fleet_service

    return fleet_service.register_vehicle(registration="ABC 1234", make="Toyota")


@pytest.fixture
def second_bus(db, seeded):
    from apps.fleet.services import fleet_service

    return fleet_service.register_vehicle(registration="XYZ 9876", make="Nissan")


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00701", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def tapiwa(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00702", first_name="Tapiwa", last_name="Ncube",
        gender="male",
    )


@pytest.fixture
def rudo_enrolment(rudo, year, grade4):
    return Enrolment.objects.create(
        learner=rudo, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def riding_rudo(rudo, majuru, year):
    from apps.transport.services import transport_service

    return transport_service.allocate(
        learner=rudo, route=majuru, academic_year=year,
        started_on=date(2026, 1, 12), pickup_point="Majuru shops",
    )


@pytest.fixture
def chart(db):
    from django.core.management import call_command

    from apps.finance.models import Account

    call_command("seed_chart_of_accounts", verbosity=0)
    return {a.code: a for a in Account.objects.select_related("type").all()}


@pytest.fixture
def period(db):
    from apps.finance.models import FiscalPeriod

    return FiscalPeriod.objects.create(
        name="2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)
    )


@pytest.fixture
def posting_on(db, chart, period):
    """Auto-posting switched on, with a chart and an open period in place."""
    from apps.finance.models import FinanceSettings

    settings = FinanceSettings.load()
    settings.auto_post_billing = True
    settings.save()
    return settings


@pytest.fixture
def rudo_invoice(rudo_enrolment, year, term1, seeded):
    """A Term 1 invoice for 350, so a fare has something to land on."""
    from apps.billing.models import FeeStructure, FeeStructureLine, FeeType
    from apps.billing.services import invoicing_service

    tuition = FeeType.objects.create(name="Tuition")
    structure = FeeStructure.objects.create(
        academic_year=year, term=term1, name="Term 1 Fees"
    )
    FeeStructureLine.objects.create(
        structure=structure, fee_type=tuition, amount=Decimal("350")
    )
    return invoicing_service.raise_invoice(
        enrolment=rudo_enrolment, structure=structure
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="trn-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def accountant_client(db, seeded):
    """Charging a fare is a finance operation."""
    user = User.objects.create_user(username="trn-acc", password="x")
    user.roles.add(Role.objects.get(code="accountant"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_user(db, seeded):
    user = User.objects.create_user(username="trn-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def teacher_client(teacher_user):
    client = APIClient()
    client.force_authenticate(user=teacher_user)
    return client


@pytest.fixture
def librarian_client(db, seeded):
    """No transport grant at all — the fail-closed case."""
    user = User.objects.create_user(username="trn-lib", password="x")
    user.roles.add(Role.objects.get(code="librarian"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
