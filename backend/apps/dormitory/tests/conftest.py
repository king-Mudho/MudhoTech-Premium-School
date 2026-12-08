from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.dormitory.models import Hostel, HostelType, Room, RoomType
from apps.learners.models import Learner


@pytest.fixture
def year(db, seeded):
    from apps.schoolsettings.models import AcademicYear

    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31),
        # "My classes" are this year's (BR-ACAD-009), as in the other apps' fixtures.
        is_current=True,
    )


@pytest.fixture
def double(db, seeded):
    return RoomType.objects.create(name="Double")


@pytest.fixture
def girls_house(db, seeded):
    return Hostel.objects.create(
        code="GH", name="Nyasha House", hostel_type=HostelType.GIRLS, intake=100
    )


@pytest.fixture
def boys_house(db, seeded):
    return Hostel.objects.create(
        code="BH", name="Tafara House", hostel_type=HostelType.BOYS, intake=100
    )


@pytest.fixture
def mixed_house(db, seeded):
    return Hostel.objects.create(
        code="MH", name="Chiedza House", hostel_type=HostelType.MIXED, intake=4
    )


@pytest.fixture
def girls_room(girls_house, double):
    """Two beds, $250 a term."""
    return Room.objects.create(
        hostel=girls_house,
        room_type=double,
        room_no="G1",
        bed_count=2,
        boarding_fee=Decimal("250.00"),
    )


@pytest.fixture
def girls_room_2(girls_house, double):
    return Room.objects.create(
        hostel=girls_house,
        room_type=double,
        room_no="G2",
        bed_count=3,
        boarding_fee=Decimal("250.00"),
    )


@pytest.fixture
def boys_room(boys_house, double):
    return Room.objects.create(
        hostel=boys_house,
        room_type=double,
        room_no="B1",
        bed_count=2,
        boarding_fee=Decimal("250.00"),
    )


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00201", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def anesu(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00202", first_name="Anesu", last_name="Moyo",
        gender="female",
    )


@pytest.fixture
def tapiwa(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00203", first_name="Tapiwa", last_name="Ncube",
        gender="male",
    )


@pytest.fixture
def boarded_rudo(rudo, girls_room, year):
    from apps.dormitory.services import allocation_service

    return allocation_service.allocate(
        learner=rudo, room=girls_room, academic_year=year,
        allocated_on=date(2026, 1, 12),
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="drm-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_user(db, seeded):
    user = User.objects.create_user(username="drm-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def teacher_client(teacher_user):
    client = APIClient()
    client.force_authenticate(user=teacher_user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """No dormitory grant at all — the fail-closed case."""
    user = User.objects.create_user(username="drm-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
