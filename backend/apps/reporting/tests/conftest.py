from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.finance.models import Account, FiscalPeriod


@pytest.fixture
def chart(db, seeded):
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
def post(chart, period):
    """
    Post a balanced entry.

    `create_entry` posts by default, so there is nothing to post afterwards.
    """
    from apps.finance.services import posting_service

    def _post(*, on, lines, narration="Test entry"):
        return posting_service.create_entry(
            entry_date=on, narration=narration, lines=lines
        )

    return _post


@pytest.fixture
def d(chart):
    """`d("1100", 500)` — a debit line."""

    def _d(code, amount):
        return {"account": chart[code], "debit": Decimal(str(amount))}

    return _d


@pytest.fixture
def c(chart):
    """`c("4000", 500)` — a credit line."""

    def _c(code, amount):
        return {"account": chart[code], "credit": Decimal(str(amount))}

    return _c


# ------------------------------------------------------------------- clients


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="rpt-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    return _client(user)


@pytest.fixture
def accountant_client(db, seeded):
    user = User.objects.create_user(username="rpt-acc", password="x")
    user.roles.add(Role.objects.get(code="accountant"))
    return _client(user)


@pytest.fixture
def teacher_client(db, seeded):
    """Holds no `reporting.financial` grant — the fail-closed case."""
    user = User.objects.create_user(username="rpt-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return _client(user)


@pytest.fixture
def teacher_user(teacher_client):
    return User.objects.get(username="rpt-tch")


@pytest.fixture
def admin_user(admin_client):
    return User.objects.get(username="rpt-adm")


# -------------------------------------------------------------- fixed assets


@pytest.fixture
def asset_category(chart):
    """A category wired to real depreciation accounts, so it can post."""
    from apps.fixedassets.models import AssetCategory, DepreciationMethod

    method = DepreciationMethod.objects.create(
        name="Straight line 5 years", basis="straight_line", useful_life_years=5
    )
    return AssetCategory.objects.create(
        code="FURN",
        name="Furniture",
        asset_account=chart["1500"],
        accumulated_depreciation_account=chart["1600"],
        depreciation_expense_account=chart["5700"],
        default_method=method,
    )


@pytest.fixture
def desk(asset_category, period):
    """
    One asset, in service, costing 1000 with no residual.

    Depends on `period` because impairing it posts, and a posting needs an open
    fiscal period to land in.
    """
    from apps.fixedassets.models import Asset, AssetStatus

    return Asset.objects.create(
        code="FA-0001",
        name="Staff room desk",
        category=asset_category,
        method=asset_category.default_method,
        purchase_date=date(2026, 1, 10),
        in_service_date=date(2026, 1, 10),
        cost=Decimal("1000.0000"),
        residual_value=Decimal("0.0000"),
        location="Staff room",
        status=AssetStatus.IN_USE,
    )
