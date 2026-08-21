from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.learners.models import Learner
from apps.uniforms.models import UniformProduct
from apps.uniforms.services import catalogue_service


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
def shop(db, seeded):
    from apps.inventory.models import Store

    return Store.objects.create(code="SHOP", name="Uniform Shop")


@pytest.fixture
def shirt(db, seeded):
    return UniformProduct.objects.create(code="SHIRT", name="School Shirt")


@pytest.fixture
def shirt_m(shirt):
    """One shirt, size M, white — $12.50 retail on $8.00 cost."""
    return catalogue_service.create_variant(
        product=shirt,
        size="M",
        colour="White",
        selling_price=Decimal("12.50"),
        unit_cost=Decimal("8.00"),
        reorder_level=5,
    )


@pytest.fixture
def shirt_l(shirt):
    return catalogue_service.create_variant(
        product=shirt,
        size="L",
        colour="White",
        selling_price=Decimal("14.00"),
        unit_cost=Decimal("9.00"),
    )


@pytest.fixture
def stocked_shirt_m(shirt_m, shop):
    """50 in the shop."""
    from apps.inventory.services import stock_service

    stock_service.receive_stock(
        item=shirt_m.item, store=shop, quantity=50, moved_on=date(2026, 1, 5)
    )
    return shirt_m


@pytest.fixture
def stocked_shirt_l(shirt_l, shop):
    from apps.inventory.services import stock_service

    stock_service.receive_stock(
        item=shirt_l.item, store=shop, quantity=20, moved_on=date(2026, 1, 5)
    )
    return shirt_l


@pytest.fixture
def learner(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00099",
        first_name="Rudo",
        last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="uni-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """The role MKS granted uniform permissions to, which had no effect."""
    user = User.objects.create_user(username="uni-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(db, seeded):
    """A teacher has no uniform grant at all — the fail-closed case."""
    user = User.objects.create_user(username="uni-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
