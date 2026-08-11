from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.payroll.models import (
    LeaveType,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureLine,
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
def teacher(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Tendai", last_name="Moyo", email="t.moyo@example.com"
    )


@pytest.fixture
def clerk(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Rudo", last_name="Ncube", email="r.ncube@example.com"
    )


@pytest.fixture
def housing(db):
    """A fixed earning."""
    return SalaryComponent.objects.create(
        code="HOUSE", name="Housing allowance", kind="earning", basis="fixed", sequence=10
    )


@pytest.fixture
def transport_pct(db):
    """An earning that is a percentage of basic."""
    return SalaryComponent.objects.create(
        code="TRANS", name="Transport allowance", kind="earning",
        basis="percent_of_basic", sequence=20,
    )


@pytest.fixture
def paye(chart):
    """A deduction on gross — so it must resolve after the earnings."""
    return SalaryComponent.objects.create(
        code="PAYE", name="PAYE", kind="deduction", basis="percent_of_gross",
        is_statutory=True, sequence=90, account=chart["2200"],
    )


@pytest.fixture
def pension(chart):
    return SalaryComponent.objects.create(
        code="PENS", name="Pension", kind="deduction", basis="percent_of_basic",
        sequence=80, account=chart["2200"],
    )


@pytest.fixture
def structure(teacher, housing, transport_pct, paye):
    """
    Basic 1,000 + housing 200 + transport 10% of basic (100) = gross 1,300.
    PAYE at 20% of gross = 260. Net 1,040.
    """
    s = SalaryStructure.objects.create(
        staff=teacher, effective_from=date(2026, 1, 1), basic_salary=Decimal("1000")
    )
    SalaryStructureLine.objects.create(structure=s, component=housing, amount=Decimal("200"))
    SalaryStructureLine.objects.create(
        structure=s, component=transport_pct, percent=Decimal("10")
    )
    SalaryStructureLine.objects.create(structure=s, component=paye, percent=Decimal("20"))
    return s


@pytest.fixture
def run(db):
    from apps.payroll.services import payroll_service

    return payroll_service.create_run(
        period_start=date(2026, 3, 1), period_end=date(2026, 3, 31)
    )


@pytest.fixture
def annual_leave(db):
    return LeaveType.objects.create(
        code="ANN", name="Annual leave", is_paid=True,
        default_days_per_year=Decimal("22"),
    )


@pytest.fixture
def unpaid_leave(db):
    return LeaveType.objects.create(
        code="UNP", name="Unpaid leave", is_paid=False,
        default_days_per_year=Decimal("30"),
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def hr_client(db, seeded):
    user = User.objects.create_user(username="hr", password="x")
    user.roles.add(Role.objects.get(code="hr_officer"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def accountant_client(db, seeded):
    """Finance authorises and pays what HR prepared."""
    user = User.objects.create_user(username="acc", password="x")
    user.roles.add(Role.objects.get(code="accountant"))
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
