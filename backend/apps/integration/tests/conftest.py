"""
One whole school, wired the way the modules actually connect.

Module suites build the minimum their module needs. These tests need the
opposite: a school where a learner is enrolled, invoiced, paid, marked and
reported on, so a flow can be followed from one end to the other and the seams
are the thing under test.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.academics.models import (
    ClassLevel,
    ClassSection,
    Section,
    Subject,
    SubjectAllocation,
)
from apps.accounts.models import Role, User, UserType
from apps.billing.models import FeeStructure, FeeStructureLine, FeeType
from apps.finance.models import Account, FiscalPeriod
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicTerm, AcademicYear
from apps.staff.models import Department, Designation, StaffProfile

#: A year in the past, so nothing here depends on today's date. A test whose
#: fixtures drift into the future starts failing on a calendar boundary for
#: reasons that have nothing to do with the code — module 23 lost an afternoon
#: to exactly that.
YEAR = 2026
TERM_START = date(YEAR, 1, 12)
TERM_END = date(YEAR, 4, 2)


# ------------------------------------------------------------------ calendar


@pytest.fixture
def year(db):
    return AcademicYear.objects.create(
        name=str(YEAR),
        start_date=date(YEAR, 1, 5),
        end_date=date(YEAR, 12, 4),
        is_current=True,
    )


@pytest.fixture
def term(year):
    return AcademicTerm.objects.create(
        year=year,
        name="Term 1",
        sequence=1,
        start_date=TERM_START,
        end_date=TERM_END,
        is_current=True,
    )


@pytest.fixture
def term2(year):
    return AcademicTerm.objects.create(
        year=year,
        name="Term 2",
        sequence=2,
        start_date=date(YEAR, 5, 4),
        end_date=date(YEAR, 8, 6),
    )


@pytest.fixture
def fiscal_period(db):
    """
    The finance calendar, which is **not** the academic one.

    Keeping them separate is the point: a school's financial year and its
    teaching year rarely line up, and every posting path has to find its period
    by date rather than by term.

    Ten years of them, because depreciation runs walk forward through time and
    posting into a year with no period is a hard failure — correctly, but it
    makes a long-running test fail for a reason that is not the one under test.
    """
    periods = [
        FiscalPeriod.objects.create(
            name=str(y), start_date=date(y, 1, 1), end_date=date(y, 12, 31)
        )
        for y in range(YEAR, YEAR + 10)
    ]
    return periods[0]


# ------------------------------------------------------------------- academics


@pytest.fixture
def class_section(db):
    level = ClassLevel.objects.create(name="Form 1", sequence=1)
    section = Section.objects.create(name="A")
    return ClassSection.objects.create(class_level=level, section=section)


@pytest.fixture
def subject(db):
    return Subject.objects.create(name="Mathematics", code="MAT")


# ----------------------------------------------------------------- the people


@pytest.fixture
def chart(db):
    from django.core.management import call_command

    call_command("seed_chart_of_accounts", verbosity=0)
    return {a.code: a for a in Account.objects.select_related("type").all()}


def _user(username, role_code, *, user_type=UserType.STAFF, **extra):
    user = User.objects.create_user(
        username=username, password="integration-pass", user_type=user_type, **extra
    )
    if role_code:
        user.roles.add(Role.objects.get(code=role_code))
    return user


@pytest.fixture
def admin(db, seeded):
    return _user("int.admin", "admin", first_name="Ada", last_name="Admin")


@pytest.fixture
def accountant(db, seeded):
    return _user("int.accountant", "accountant", first_name="Abel", last_name="Books")


@pytest.fixture
def cashier(db, seeded):
    return _user("int.cashier", "cashier", first_name="Cass", last_name="Till")


@pytest.fixture
def teacher(db, seeded):
    return _user("int.teacher", "teacher", first_name="Tari", last_name="Chalk")


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_client(admin):
    return _client(admin)


@pytest.fixture
def accountant_client(accountant):
    return _client(accountant)


@pytest.fixture
def cashier_client(cashier):
    return _client(cashier)


@pytest.fixture
def teacher_client(teacher):
    return _client(teacher)


@pytest.fixture
def staff_member(teacher):
    department = Department.objects.create(name="Sciences")
    designation = Designation.objects.create(name="Teacher")
    return StaffProfile.objects.create(
        user=teacher,
        employee_id="EMP001",
        department=department,
        designation=designation,
        joined_on=date(YEAR - 2, 1, 10),
    )


# ---------------------------------------------------------------- the learners


@pytest.fixture
def learners(db, seeded):
    return [
        Learner.objects.create(
            admission_no=f"ADM{n:04d}",
            first_name=f"Learner{n}",
            last_name="Test",
            gender="female" if n % 2 else "male",
            admitted_on=date(YEAR, 1, 8),
        )
        for n in range(1, 4)
    ]


@pytest.fixture
def learner(learners):
    return learners[0]


@pytest.fixture
def enrolments(learners, year, class_section):
    return [
        Enrolment.objects.create(
            learner=learner,
            academic_year=year,
            class_section=class_section,
            roll_no=str(index),
            enrolled_on=TERM_START,
        )
        for index, learner in enumerate(learners, start=1)
    ]


@pytest.fixture
def enrolment(enrolments):
    return enrolments[0]


@pytest.fixture
def allocation(year, class_section, subject, staff_member):
    return SubjectAllocation.objects.create(
        academic_year=year,
        class_section=class_section,
        subject=subject,
        teacher=staff_member.user,
    )


# --------------------------------------------------------------------- the fees


@pytest.fixture
def fee_types(db):
    return {
        "tuition": FeeType.objects.create(name="Tuition", code="TUI"),
        "levy": FeeType.objects.create(name="Development Levy", code="LEVY"),
    }


@pytest.fixture
def structure(year, term, fee_types):
    """Tuition 300 + Levy 50 = 350."""
    fs = FeeStructure.objects.create(
        academic_year=year, term=term, name="Term 1 Fees"
    )
    FeeStructureLine.objects.create(
        structure=fs, fee_type=fee_types["tuition"], amount=Decimal("300"),
        due_on=TERM_START + timedelta(days=14),
    )
    FeeStructureLine.objects.create(
        structure=fs, fee_type=fee_types["levy"], amount=Decimal("50"),
        due_on=TERM_START + timedelta(days=14),
    )
    return fs


@pytest.fixture
def school(
    year, term, fiscal_period, chart, class_section, subject, learners, enrolments,
    staff_member, allocation, fee_types, structure, admin, accountant, cashier,
    auto_posting,
):
    """
    Everything above, in one fixture, for tests that need the whole school.

    Requesting it by name makes a test's dependency on *the system* rather than
    on one module explicit at the point of use.
    """
    return {
        "year": year,
        "term": term,
        "period": fiscal_period,
        "chart": chart,
        "class_section": class_section,
        "subject": subject,
        "learners": learners,
        "enrolments": enrolments,
        "staff": staff_member,
        "allocation": allocation,
        "fee_types": fee_types,
        "structure": structure,
        "admin": admin,
        "accountant": accountant,
        "cashier": cashier,
        "finance_settings": auto_posting,
    }


@pytest.fixture
def auto_posting(db):
    """
    Switch Billing's ledger posting on.

    Off by default, deliberately: a school that has not adopted double entry
    must not have its invoicing blocked by an accounting requirement it is not
    using (BR-FIN-041). Every flow that follows money into the ledger has to ask
    for it explicitly, which keeps the two states visible rather than assumed.
    """
    from apps.finance.models import FinanceSettings

    settings = FinanceSettings.load()
    settings.auto_post_billing = True
    settings.save(update_fields=["auto_post_billing"])
    return settings


@pytest.fixture
def guardians(learners):
    """
    A reachable parent for every learner.

    Notifications resolve to *people with an address*, so a school whose
    guardians have no email or phone raises no campaign at all — and a test
    without them proves the wiring works when in fact nothing was ever sent.
    """
    from apps.learners.models import Guardian, GuardianRelationship, LearnerGuardian

    made = []
    for index, learner in enumerate(learners, start=1):
        guardian = Guardian.objects.create(
            first_name=f"Parent{index}",
            last_name="Test",
            email=f"parent{index}@example.test",
            phone=f"07710000{index:02d}",
        )
        LearnerGuardian.objects.create(
            learner=learner,
            guardian=guardian,
            relationship=GuardianRelationship.MOTHER,
            is_primary=True,
        )
        learner.guardians.add(guardian)
        made.append(guardian)
    return made


@pytest.fixture
def notifications_on(db, seeded):
    """
    Switch every notification rule on.

    They ship **off** — `seed_foundation` writes each rule with all three
    channels false and `is_active` false, so a fresh school is silent until
    somebody chooses otherwise. That is the right default and it means any test
    of the wiring has to opt in, or it passes for the wrong reason.
    """
    from apps.messaging.models import NotificationRule

    NotificationRule.objects.update(
        send_email=True, send_sms=False, send_in_app=True, is_active=True
    )
    return NotificationRule.objects.all()
