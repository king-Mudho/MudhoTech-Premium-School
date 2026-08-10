from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.finance.models import Account, FiscalPeriod


@pytest.fixture
def chart(db):
    """The seeded chart of accounts, as a code -> Account map."""
    from django.core.management import call_command

    call_command("seed_chart_of_accounts", verbosity=0)
    return {a.code: a for a in Account.objects.select_related("type").all()}


@pytest.fixture
def period(db):
    return FiscalPeriod.objects.create(
        name="2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31)
    )


@pytest.fixture
def prior_period(db):
    return FiscalPeriod.objects.create(
        name="2025", start_date=date(2025, 1, 1), end_date=date(2025, 12, 31)
    )


@pytest.fixture
def cash(chart):
    return chart["1000"]


@pytest.fixture
def bank(chart):
    return chart["1100"]


@pytest.fixture
def receivable(chart):
    return chart["1200"]


@pytest.fixture
def fee_income(chart):
    return chart["4000"]


@pytest.fixture
def utilities(chart):
    return chart["5300"]


@pytest.fixture
def simple_entry(chart, period):
    """Dr Bank 1000, Cr Fee Income 1000 — the smallest balanced entry."""
    from apps.finance.services import posting_service

    return posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Fees banked",
        lines=[
            {"account": chart["1100"], "debit": Decimal("1000")},
            {"account": chart["4000"], "credit": Decimal("1000")},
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
