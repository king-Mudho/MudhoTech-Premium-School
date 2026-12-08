from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.certificates.models import CertificateTemplate, IdCardTemplate
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicYear


def approved(template):
    """Test setup: mark a design approved, as review would (BR-CRT-020)."""
    template.status = "approved"
    template.save(update_fields=["status"])
    return template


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
def transfer_template(db, seeded):
    """The legacy sample, with its placeholder tokens."""
    return CertificateTemplate.objects.create(
        name="Transfer Certificate",
        audience="learner",
        body=(
            "This is to certify that [name], admission number [admission_no], "
            "born on [dob], was a learner of [class] at [school_name]. "
            "Issued on [issued_on] under serial [serial]."
        ),
        center_header="Transfer Certificate",
        status="approved",  # issuing needs an approved design (BR-CRT-020)
    )


@pytest.fixture
def staff_template(db, seeded):
    return CertificateTemplate.objects.create(
        name="Service Certificate",
        audience="staff",
        body="[name] ([employee_id]) served as [designation] from [joined_on].",
        status="approved",
    )


@pytest.fixture
def learner_card(db, seeded):
    return IdCardTemplate.objects.create(
        name="Learner ID Card",
        audience="learner",
        title="Student Identity Card",
        visible_fields=["admission_no", "name", "class", "dob", "blood_group"],
        valid_months=12,
        status="approved",
    )


@pytest.fixture
def tapiwa(db, seeded):
    return Learner.objects.create(
        admission_no="ADM01101",
        first_name="Tapiwa",
        last_name="Ncube",
        gender="male",
        date_of_birth=date(2014, 5, 20),
        current_address="12 Samora Machel Ave, Harare",
        admitted_on=date(2020, 1, 13),
    )


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM01102", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def tapiwa_enrolment(tapiwa, year, grade4):
    return Enrolment.objects.create(
        learner=tapiwa, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def teacher_profile(db, seeded):
    from apps.staff.services import staff_service

    return staff_service.onboard_staff(
        first_name="Chipo", last_name="Dube", email="c.dube@example.com"
    )


@pytest.fixture
def issued_certificate(transfer_template, tapiwa, tapiwa_enrolment):
    from apps.certificates.services import issuing_service

    return issuing_service.issue_certificate(
        template=transfer_template, learner=tapiwa, issued_on=date(2026, 3, 1)
    )


@pytest.fixture
def issued_card(learner_card, tapiwa):
    from apps.certificates.services import issuing_service

    return issuing_service.issue_id_card(
        template=learner_card, learner=tapiwa, issued_on=date(2026, 1, 15)
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="crt-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(db, seeded):
    """No certificates grant — the fail-closed case."""
    user = User.objects.create_user(username="crt-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    user = User.objects.create_user(username="crt-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
