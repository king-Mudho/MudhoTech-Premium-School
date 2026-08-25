from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.helpdesk.models import ComplaintType, ReferenceSource, VisitPurpose
from apps.learners.models import Learner


@pytest.fixture
def newspaper(db, seeded):
    return ReferenceSource.objects.create(name="Newspaper advertisement")


@pytest.fixture
def meeting(db, seeded):
    return VisitPurpose.objects.create(name="Meeting")


@pytest.fixture
def facilities(db, seeded):
    """A type name longer than legacy's `varchar(15)` would hold."""
    return ComplaintType.objects.create(name="Facilities and maintenance")


@pytest.fixture
def grade4(db, seeded):
    from apps.academics.models import ClassLevel

    return ClassLevel.objects.create(name="Grade 4", sequence=4)


@pytest.fixture
def officer(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Nyasha", last_name="Moyo", email="n.moyo@example.com"
    )


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM01201", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def enquiry(newspaper, grade4, db, seeded):
    from apps.helpdesk.services import frontoffice_service

    return frontoffice_service.log_enquiry(
        name="Mrs Chikafu",
        contact="+263 77 123 4567",
        source="referral",
        reference_source=newspaper,
        class_level=grade4,
        enquired_on=date(2026, 2, 10),
        follow_up_on=date(2026, 2, 17),
        description="Asking about a place in Grade 4 for two children.",
    )


@pytest.fixture
def complaint(facilities, db, seeded):
    from apps.helpdesk.services import frontoffice_service

    today = timezone.localdate()
    return frontoffice_service.log_complaint(
        name="Mr Ncube",
        complaint_type=facilities,
        description="The Grade 4 classroom window has been broken for a week.",
        received_on=today - timedelta(days=2),
        due_on=today + timedelta(days=5),
    )


@pytest.fixture
def overdue_complaint(facilities, db, seeded):
    from apps.helpdesk.services import frontoffice_service

    today = timezone.localdate()
    return frontoffice_service.log_complaint(
        name="Mrs Dube",
        complaint_type=facilities,
        description="No response to my earlier note.",
        received_on=today - timedelta(days=20),
        due_on=today - timedelta(days=5),
    )


@pytest.fixture
def visitor(meeting, db, seeded):
    from apps.helpdesk.services import frontoffice_service

    return frontoffice_service.sign_in(
        name="Mr Banda",
        purpose=meeting,
        visiting="The head teacher",
        contact="+263 71 987 6543",
        number_of_people=2,
        signed_in_at=timezone.now() - timedelta(minutes=45),
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="hlp-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """The Cashier holds `helpdesk.*` RW — the front desk is their job."""
    user = User.objects.create_user(username="hlp-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(db, seeded):
    """No helpdesk grant — the fail-closed case."""
    user = User.objects.create_user(username="hlp-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
