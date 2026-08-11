from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.partners.services import partner_service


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
def customer(chart, period):
    return partner_service.create_partner(
        name="Chikwati Trading", is_customer=True, payment_terms_days=30
    )


@pytest.fixture
def supplier(chart, period):
    return partner_service.create_partner(
        name="Moyo Stationers", is_supplier=True, payment_terms_days=14
    )


@pytest.fixture
def both(chart, period):
    """A party that both buys and sells — legacy needed two records for this."""
    return partner_service.create_partner(
        name="Ncube Enterprises", is_customer=True, is_supplier=True
    )


@pytest.fixture
def sales_invoice(customer, chart, period):
    """10 units at 100, 10% off = 900. The figure legacy could not produce."""
    from apps.partners.services import invoicing_service

    return invoicing_service.create_invoice(
        partner=customer,
        kind="sales",
        invoice_date=date(2026, 3, 1),
        lines=[
            {
                "description": "Textbooks",
                "quantity": Decimal("10"),
                "unit_price": Decimal("100"),
                "discount_percent": Decimal("10"),
            }
        ],
    )


@pytest.fixture
def purchase_invoice(supplier, chart, period):
    from apps.partners.services import invoicing_service

    return invoicing_service.create_invoice(
        partner=supplier,
        kind="purchase",
        invoice_date=date(2026, 3, 1),
        lines=[
            {
                "description": "Exercise books",
                "quantity": Decimal("50"),
                "unit_price": Decimal("20"),
            }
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
