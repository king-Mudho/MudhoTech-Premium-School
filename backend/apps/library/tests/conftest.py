from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.library.models import Book, LibraryMember, LibrarySettings


@pytest.fixture
def settings_14_days(db):
    """A fortnight's loan, 50c a day, capped at 20."""
    obj = LibrarySettings.load()
    obj.loan_period_days = 14
    obj.fine_per_day = Decimal("0.50")
    obj.max_fine_per_loan = Decimal("20")
    obj.renewals_allowed = 1
    obj.save()
    return obj


@pytest.fixture
def atlas(settings_14_days):
    return Book.objects.create(
        accession_no="LIB0001",
        title="Atlas of Zimbabwe",
        author="Chikwati",
        total_copies=2,
        unit_cost=Decimal("35.00"),
    )


@pytest.fixture
def single_copy(settings_14_days):
    return Book.objects.create(
        accession_no="LIB0002", title="Rare Manuscript", total_copies=1
    )


@pytest.fixture
def learner(db, seeded):
    from apps.learners.models import Learner

    return Learner.objects.create(
        admission_no="ADM00001",
        first_name="Tanaka",
        last_name="Chikwati",
        gender="female",
        date_of_birth=date(2016, 4, 2),
    )


@pytest.fixture
def teacher(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Tendai", last_name="Moyo", email="t.moyo@example.com"
    )


@pytest.fixture
def member(learner, settings_14_days):
    return LibraryMember.objects.create(
        card_no="LC0001", learner=learner, joined_on=date(2026, 1, 1), borrowing_limit=2
    )


@pytest.fixture
def staff_member(teacher, settings_14_days):
    return LibraryMember.objects.create(
        card_no="LC0002", staff=teacher, joined_on=date(2026, 1, 1), borrowing_limit=5
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def librarian_client(db, seeded):
    user = User.objects.create_user(username="lib", password="x")
    user.roles.add(Role.objects.get(code="librarian"))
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
