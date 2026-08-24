from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicTerm, AcademicYear
from apps.sport.models import Sport, Team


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

    return ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 4", sequence=4),
        section=Section.objects.create(name="A"),
    )


@pytest.fixture
def soccer(db, seeded):
    """The one sport in the legacy data — `(1, 'soccer', 'under 16', 'Male', 1)`."""
    return Sport.objects.create(code="SOC", name="Soccer")


@pytest.fixture
def netball(db, seeded):
    return Sport.objects.create(code="NET", name="Netball")


@pytest.fixture
def coach(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Farai", last_name="Moyo", email="f.moyo@example.com"
    )


@pytest.fixture
def u16_boys(soccer, year, coach):
    return Team.objects.create(
        sport=soccer,
        name="Under-16 Boys",
        age_group="Under 16",
        gender="boys",
        coach=coach,
        academic_year=year,
        venue="Main pitch",
        fee=Decimal("25.00"),
        max_players=2,
    )


@pytest.fixture
def u16_girls(netball, year):
    return Team.objects.create(
        sport=netball,
        name="Under-16 Girls",
        age_group="Under 16",
        gender="girls",
        academic_year=year,
        fee=Decimal("18.50"),
    )


@pytest.fixture
def first_eleven(soccer, year):
    return Team.objects.create(
        sport=soccer,
        name="First XI",
        age_group="Open",
        gender="boys",
        academic_year=year,
        fee=Decimal("40.00"),
    )


@pytest.fixture
def tapiwa(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00901", first_name="Tapiwa", last_name="Ncube",
        gender="male",
    )


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00902", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def tendai(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00903", first_name="Tendai", last_name="Zulu",
        gender="male",
    )


@pytest.fixture
def tapiwa_enrolment(tapiwa, year, grade4):
    return Enrolment.objects.create(
        learner=tapiwa, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def playing_tapiwa(tapiwa, u16_boys):
    from apps.sport.services import sport_service

    return sport_service.join_team(
        learner=tapiwa, team=u16_boys, joined_on=date(2026, 1, 20),
        position="Goalkeeper",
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
    from apps.finance.models import FinanceSettings

    settings = FinanceSettings.load()
    settings.auto_post_billing = True
    settings.save()
    return settings


@pytest.fixture
def tapiwa_invoice(tapiwa_enrolment, year, term1, seeded):
    """A Term 1 invoice for 350, so a team fee has something to land on."""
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
        enrolment=tapiwa_enrolment, structure=structure
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="spt-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def accountant_client(db, seeded):
    """Charging a team fee is a finance operation."""
    user = User.objects.create_user(username="spt-acc", password="x")
    user.roles.add(Role.objects.get(code="accountant"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_user(db, seeded):
    user = User.objects.create_user(username="spt-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def teacher_client(teacher_user):
    client = APIClient()
    client.force_authenticate(user=teacher_user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """No sport grant at all — the fail-closed case."""
    user = User.objects.create_user(username="spt-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
