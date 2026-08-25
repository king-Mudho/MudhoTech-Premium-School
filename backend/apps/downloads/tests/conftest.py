from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.downloads.models import DownloadCategory
from apps.learners.models import Enrolment, Learner
from apps.schoolsettings.models import AcademicYear


def a_file(name="notes.pdf", size=1024):
    """A small uploaded file, named so its extension is what matters."""
    return SimpleUploadedFile(name, b"x" * size, content_type="application/pdf")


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
def study_material(db, seeded):
    return DownloadCategory.objects.create(name="Study Material", sequence=10)


@pytest.fixture
def teacher_role(db, seeded):
    return Role.objects.get(code="teacher")


@pytest.fixture
def learner_user(db, seeded):
    """A learner with a login, enrolled in Grade 4."""
    user = User.objects.create_user(username="dwn-lrn", password="x")
    user.roles.add(Role.objects.get(code="learner"))
    return user


@pytest.fixture
def rudo(learner_user, year, grade4):
    learner = Learner.objects.create(
        admission_no="ADM01301",
        first_name="Rudo",
        last_name="Chikafu",
        gender="female",
        user=learner_user,
    )
    Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=grade4, roll_no="01"
    )
    return learner


@pytest.fixture
def learner_client(learner_user, rudo):
    client = APIClient()
    client.force_authenticate(user=learner_user)
    return client


@pytest.fixture
def public_file(study_material, db, seeded):
    """Shared with everyone signed in."""
    from apps.downloads.services import download_service

    return download_service.share(
        title="School calendar",
        category=study_material,
        file=a_file("calendar.pdf"),
        visibility="everyone",
    )


@pytest.fixture
def teacher_file(study_material, teacher_role, db, seeded):
    from apps.downloads.services import download_service

    return download_service.share(
        title="Staff handbook",
        category=study_material,
        file=a_file("handbook.pdf"),
        visibility="roles",
        roles=[teacher_role],
    )


@pytest.fixture
def grade4_file(study_material, grade4, db, seeded):
    from apps.downloads.services import download_service

    return download_service.share(
        title="Grade 4 worksheet",
        category=study_material,
        file=a_file("worksheet.pdf"),
        visibility="classes",
        class_sections=[grade4],
    )


@pytest.fixture
def grade5_file(study_material, grade5, db, seeded):
    from apps.downloads.services import download_service

    return download_service.share(
        title="Grade 5 worksheet",
        category=study_material,
        file=a_file("worksheet5.pdf"),
        visibility="classes",
        class_sections=[grade5],
    )


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="dwn-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def teacher_client(db, seeded):
    user = User.objects.create_user(username="dwn-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def cashier_client(db, seeded):
    """Holds no `downloads` grant — the fail-closed case."""
    user = User.objects.create_user(username="dwn-csh", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    return client
