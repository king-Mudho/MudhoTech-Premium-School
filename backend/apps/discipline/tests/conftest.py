from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.discipline.models import IncidentCategory, IncidentType
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicYear


@pytest.fixture
def year(db, seeded):
    return AcademicYear.objects.create(
        name="2026", start_date=date(2026, 1, 5), end_date=date(2026, 12, 4),
        is_current=True,
    )


@pytest.fixture
def grade4(db, seeded):
    from apps.academics.models import ClassLevel, ClassSection, Section

    return ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 4", sequence=4),
        section=Section.objects.create(name="A"),
    )


@pytest.fixture
def grade5(db, seeded):
    from apps.academics.models import ClassLevel, ClassSection, Section

    return ClassSection.objects.create(
        class_level=ClassLevel.objects.create(name="Grade 5", sequence=5),
        section=Section.objects.create(name="B"),
    )


@pytest.fixture
def behaviour(db, seeded):
    return IncidentCategory.objects.create(name="Behaviour")


@pytest.fixture
def lateness(behaviour):
    return IncidentType.objects.create(
        category=behaviour, name="Late to class", default_severity="minor"
    )


@pytest.fixture
def fighting(behaviour):
    return IncidentType.objects.create(
        category=behaviour, name="Fighting", default_severity="serious"
    )


@pytest.fixture
def reporter(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Chipo", last_name="Dube", email="c.dube@example.com"
    )


@pytest.fixture
def head(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Simba", last_name="Nyoni", email="s.nyoni@example.com"
    )


@pytest.fixture
def tapiwa(db, seeded):
    return Learner.objects.create(
        admission_no="ADM01001", first_name="Tapiwa", last_name="Ncube",
        gender="male",
    )


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM01002", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def tapiwa_enrolment(tapiwa, year, grade4):
    return Enrolment.objects.create(
        learner=tapiwa, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def rudo_enrolment(rudo, year, grade5):
    return Enrolment.objects.create(
        learner=rudo, academic_year=year, class_section=grade5, roll_no="02"
    )


@pytest.fixture
def minor_incident(tapiwa, tapiwa_enrolment, lateness, year, reporter):
    from apps.discipline.services import discipline_service

    return discipline_service.log_incident(
        learner=tapiwa,
        incident_type=lateness,
        academic_year=year,
        description="Arrived 20 minutes after the bell.",
        occurred_on=date(2026, 2, 10),
        reported_by=reporter,
    )


@pytest.fixture
def serious_incident(tapiwa, tapiwa_enrolment, fighting, year, reporter, head):
    from apps.discipline.services import discipline_service

    return discipline_service.log_incident(
        learner=tapiwa,
        incident_type=fighting,
        academic_year=year,
        description="Altercation in the corridor at break.",
        occurred_on=date(2026, 3, 2),
        reported_by=reporter,
        reported_to=head,
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="dis-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_user(db, seeded):
    user = User.objects.create_user(username="dis-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def teacher_client(teacher_user):
    client = APIClient()
    client.force_authenticate(user=teacher_user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """No discipline grant at all — the fail-closed case."""
    user = User.objects.create_user(username="dis-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
