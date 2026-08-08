import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.staff.models import Department, Designation
from apps.staff.services import staff_service


@pytest.fixture
def seeded(db):
    call_command("seed_foundation", verbosity=0)


@pytest.fixture
def department(db):
    return Department.objects.create(name="INFANT DEPARTMENT")


@pytest.fixture
def designation(db):
    return Designation.objects.create(name="Head Teacher")


@pytest.fixture
def staff(db, seeded, department, designation):
    return staff_service.onboard_staff(
        first_name="Tendai",
        last_name="Moyo",
        email="t.moyo@example.com",
        department=department,
        designation=designation,
        role_codes=["teacher"],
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
def teacher_client(db, seeded):
    user = User.objects.create_user(username="tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
