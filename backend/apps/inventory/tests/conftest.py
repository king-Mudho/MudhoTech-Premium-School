from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.inventory.models import Item, ItemCategory, Store


@pytest.fixture
def stationery(db):
    return ItemCategory.objects.create(name="Stationery")


@pytest.fixture
def main_store(db):
    return Store.objects.create(code="MAIN", name="Main Store")


@pytest.fixture
def annex(db):
    return Store.objects.create(code="ANNEX", name="Annex Store")


@pytest.fixture
def chalk(stationery):
    return Item.objects.create(
        code="ITM0001",
        name="Chalk box",
        category=stationery,
        unit="box",
        unit_cost=Decimal("2.50"),
        reorder_level=10,
    )


@pytest.fixture
def projector(stationery):
    """Something issued and expected back, unlike a consumable."""
    return Item.objects.create(
        code="ITM0002",
        name="Projector",
        category=stationery,
        unit_cost=Decimal("450.00"),
        reorder_level=1,
    )


@pytest.fixture
def stocked_chalk(chalk, main_store):
    """100 boxes on hand."""
    from apps.inventory.services import stock_service

    stock_service.receive_stock(
        item=chalk, store=main_store, quantity=100, moved_on=date(2026, 3, 1)
    )
    return chalk


@pytest.fixture
def stocked_projector(projector, main_store):
    from apps.inventory.services import stock_service

    stock_service.receive_stock(
        item=projector, store=main_store, quantity=3, moved_on=date(2026, 3, 1)
    )
    return projector


@pytest.fixture
def teacher(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Tendai", last_name="Moyo", email="t.moyo@example.com"
    )


@pytest.fixture
def supplier(db):
    from apps.partners.services import partner_service

    return partner_service.create_partner(name="Moyo Stationers", is_supplier=True)


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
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
