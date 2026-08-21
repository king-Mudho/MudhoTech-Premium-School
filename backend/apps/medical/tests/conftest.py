from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.learners.models import Enrolment, Learner
from apps.medical.models import AllergyType, MedicalPractitioner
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
def peanuts(db, seeded):
    return AllergyType.objects.create(name="Peanuts")


@pytest.fixture
def penicillin(db, seeded):
    return AllergyType.objects.create(name="Penicillin")


@pytest.fixture
def doctor(db, seeded):
    return MedicalPractitioner.objects.create(
        name="Dr T Marufu", practice_name="Avenues Clinic", phone="+263 4 251000"
    )


@pytest.fixture
def rudo(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00801", first_name="Rudo", last_name="Chikafu",
        gender="female",
    )


@pytest.fixture
def tapiwa(db, seeded):
    return Learner.objects.create(
        admission_no="ADM00802", first_name="Tapiwa", last_name="Ncube",
        gender="male",
    )


@pytest.fixture
def rudo_enrolment(rudo, year, grade4):
    return Enrolment.objects.create(
        learner=rudo, academic_year=year, class_section=grade4, roll_no="01"
    )


@pytest.fixture
def tapiwa_enrolment(tapiwa, year, grade5):
    return Enrolment.objects.create(
        learner=tapiwa, academic_year=year, class_section=grade5, roll_no="02"
    )


@pytest.fixture
def peanut_alert(rudo, peanuts):
    """Life-threatening, so it reaches a class teacher's list."""
    from apps.medical.services import medical_service

    return medical_service.raise_alert(
        learner=rudo,
        kind="allergy",
        allergy_type=peanuts,
        summary="Severe peanut allergy",
        severity="life_threatening",
        action_required="Administer adrenaline pen and call 994 immediately.",
        medication_location="Front office first-aid cupboard",
    )


@pytest.fixture
def mild_alert(tapiwa):
    """Low severity — deliberately not shown to a class teacher."""
    from apps.medical.services import medical_service

    return medical_service.raise_alert(
        learner=tapiwa,
        kind="dietary",
        summary="Lactose intolerant",
        severity="low",
    )


@pytest.fixture
def consultation(rudo, doctor, peanut_alert):
    from apps.medical.services import medical_service

    return medical_service.record_consultation(
        learner=rudo,
        condition="Anaphylaxis review",
        recorded_on=date(2026, 2, 10),
        practitioner=doctor,
        alert=peanut_alert,
        duration="Since birth",
        symptoms="Hives, swelling",
        treatment="Adrenaline pen prescribed",
        outcome="Stable",
        follow_up_on=date(2026, 8, 10),
    )


@pytest.fixture
def nurse_user(db, seeded):
    user = User.objects.create_user(username="med-nurse", password="x")
    user.roles.add(Role.objects.get(code="school_nurse"))
    return user


@pytest.fixture
def nurse_client(nurse_user):
    client = APIClient()
    client.force_authenticate(user=nurse_user)
    return client


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="med-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_user(db, seeded):
    user = User.objects.create_user(username="med-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def teacher_client(teacher_user):
    client = APIClient()
    client.force_authenticate(user=teacher_user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """No medical grant at all — the fail-closed case."""
    user = User.objects.create_user(username="med-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
