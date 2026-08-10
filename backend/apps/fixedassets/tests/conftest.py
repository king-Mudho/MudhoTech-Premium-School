from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.fixedassets.models import AssetCategory, DepreciationMethod
from apps.fixedassets.services import asset_service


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
def straight_line(db):
    """20% a year — a five-year life."""
    return DepreciationMethod.objects.create(
        name="Straight line 20%",
        basis="straight_line",
        annual_rate=Decimal("20"),
    )


@pytest.fixture
def five_year_life(db):
    """The same policy expressed as a life rather than a rate."""
    return DepreciationMethod.objects.create(
        name="Straight line 5 years", basis="straight_line", useful_life_years=5
    )


@pytest.fixture
def reducing_balance(db):
    return DepreciationMethod.objects.create(
        name="Reducing balance 25%",
        basis="reducing_balance",
        annual_rate=Decimal("25"),
    )


@pytest.fixture
def units_method(db):
    return DepreciationMethod.objects.create(
        name="Units of production",
        basis="units_of_production",
        total_units=Decimal("100000"),
    )


@pytest.fixture
def category(chart, period, straight_line):
    """
    Wired to the ledger, so the whole lifecycle posts.

    Depends on `period` because registering an asset under a wired category
    capitalises it, and capitalising needs an open fiscal period.
    """
    return AssetCategory.objects.create(
        code="EQUIP",
        name="Equipment",
        default_method=straight_line,
        asset_account=chart["1500"],
        accumulated_depreciation_account=chart["1300"],
        depreciation_expense_account=chart["5400"],
    )


@pytest.fixture
def unwired_category(db, straight_line):
    """No ledger accounts — a run over these assets must refuse to post."""
    return AssetCategory.objects.create(
        code="MISC", name="Miscellaneous", default_method=straight_line
    )


@pytest.fixture
def asset(category, period, db):
    """Cost 10,000, residual 1,000, in service 1 January 2026."""
    return asset_service.register_asset(
        name="Minibus",
        category=category,
        cost=Decimal("10000"),
        residual_value=Decimal("1000"),
        purchase_date=date(2026, 1, 1),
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
