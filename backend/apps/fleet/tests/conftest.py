from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.fleet.services import fleet_service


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
def bus(chart, period):
    return fleet_service.register_vehicle(
        registration="ABC1234", make="Toyota", model="Coaster", capacity=29
    )


@pytest.fixture
def van(chart, period):
    return fleet_service.register_vehicle(
        registration="XYZ7890", make="Nissan", model="NV350"
    )


@pytest.fixture
def department_centre(chart, period):
    """A non-vehicle cost centre — the vehicle report must not pick this up."""
    from apps.finance.models import CostCentre

    return CostCentre.objects.create(
        code="DEPT-SCI", name="Science Department", kind=CostCentre.Kind.DEPARTMENT
    )


def post_expense(chart, *, amount, cost_centre=None, on=date(2026, 3, 1),
                 narration="Fuel", expense_code="5400"):
    """Dr an expense, Cr bank — optionally attributed to a cost centre."""
    from apps.finance.services import posting_service

    return posting_service.create_entry(
        entry_date=on,
        narration=narration,
        lines=[
            {
                "account": chart[expense_code],
                "debit": Decimal(amount),
                "cost_centre": cost_centre,
            },
            {"account": chart["1100"], "credit": Decimal(amount)},
        ],
    )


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
def teacher_client(db, seeded):
    user = User.objects.create_user(username="tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
