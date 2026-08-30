from datetime import date

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.learners.models import Enrolment, Guardian, Learner, LearnerGuardian
from apps.messaging.models import AudienceKind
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
def teacher_role(db, seeded):
    return Role.objects.get(code="teacher")


# ------------------------------------------------------------------- people


@pytest.fixture
def tendai(db, seeded, teacher_role):
    """A teacher, with an email and a mobile."""
    from apps.staff.models import StaffProfile

    user = User.objects.create_user(
        username="msg-tch", password="x", email="tendai@school.test",
        first_name="Tendai", last_name="Moyo", user_type="staff",
    )
    user.roles.add(teacher_role)
    return StaffProfile.objects.create(
        user=user, employee_id="EMP-M01", contact_no="+263771000001"
    )


@pytest.fixture
def bursar(db, seeded):
    """Staff in a different role, so a role segment can be shown to narrow."""
    from apps.staff.models import StaffProfile

    user = User.objects.create_user(
        username="msg-bur", password="x", email="bursar@school.test",
        first_name="Ruvimbo", last_name="Sibanda", user_type="staff",
    )
    user.roles.add(Role.objects.get(code="cashier"))
    return StaffProfile.objects.create(
        user=user, employee_id="EMP-M02", contact_no="+263771000002"
    )


@pytest.fixture
def rudo(db, seeded, year, grade4):
    """A Grade 4 learner with a login."""
    user = User.objects.create_user(
        username="msg-lrn", password="x", email="rudo@school.test",
        user_type="learner",
    )
    user.roles.add(Role.objects.get(code="learner"))
    learner = Learner.objects.create(
        admission_no="ADM-M001", first_name="Rudo", last_name="Chikafu",
        gender="female", user=user, email="rudo@school.test",
        phone="+263772000001",
    )
    Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=grade4, roll_no="01"
    )
    return learner


@pytest.fixture
def tapiwa(db, seeded, year, grade5):
    """A Grade 5 learner, so a class segment can be shown to narrow."""
    learner = Learner.objects.create(
        admission_no="ADM-M002", first_name="Tapiwa", last_name="Ncube",
        gender="male", email="tapiwa@school.test", phone="+263772000002",
    )
    Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=grade5, roll_no="01"
    )
    return learner


@pytest.fixture
def farai(db, seeded, rudo):
    """Rudo's guardian, with a login."""
    user = User.objects.create_user(
        username="msg-grd", password="x", email="farai@home.test",
        user_type="guardian",
    )
    user.roles.add(Role.objects.get(code="guardian"))
    guardian = Guardian.objects.create(
        first_name="Farai", last_name="Chikafu", user=user,
        email="farai@home.test", phone="+263773000001",
    )
    LearnerGuardian.objects.create(
        learner=rudo, guardian=guardian, relationship="father", is_primary=True
    )
    return guardian


@pytest.fixture
def sibling(db, seeded, year, grade4, farai):
    """
    A second child of the same guardian, in the same class.

    ★ The case legacy resolved twice: `send_group()` walked the student table
    and read `guardian_email` off each row, so a guardian with two children
    received two copies.
    """
    learner = Learner.objects.create(
        admission_no="ADM-M003", first_name="Tanaka", last_name="Chikafu",
        gender="male", email="tanaka@school.test",
    )
    Enrolment.objects.create(
        learner=learner, academic_year=year, class_section=grade4, roll_no="02"
    )
    LearnerGuardian.objects.create(
        learner=learner, guardian=farai, relationship="father", is_primary=True
    )
    return learner


# ------------------------------------------------------------------ segments


@pytest.fixture
def all_staff():
    return {"kind": AudienceKind.ALL_STAFF}


@pytest.fixture
def grade4_learners(grade4):
    return {"kind": AudienceKind.CLASS_LEARNERS, "class_section": grade4}


@pytest.fixture
def grade4_guardians(grade4):
    return {"kind": AudienceKind.CLASS_GUARDIANS, "class_section": grade4}


# ------------------------------------------------------------------- clients


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_user(db, seeded):
    user = User.objects.create_user(
        username="msg-adm", password="x", email="admin@school.test",
        user_type="staff",
    )
    user.roles.add(Role.objects.get(code="admin"))
    return user


@pytest.fixture
def admin_client(admin_user):
    return _client(admin_user)


@pytest.fixture
def teacher_client(tendai):
    """Holds `messaging.announcement` RW but nothing on campaigns."""
    return _client(tendai.user)


@pytest.fixture
def learner_client(rudo):
    return _client(rudo.user)


@pytest.fixture
def guardian_client(farai):
    return _client(farai.user)


@pytest.fixture
def librarian_client(db, seeded):
    """Holds no messaging grant at all — the fail-closed case."""
    user = User.objects.create_user(
        username="msg-lib", password="x", user_type="staff"
    )
    user.roles.add(Role.objects.get(code="librarian"))
    return _client(user)


# ------------------------------------------------------------------ channels


@pytest.fixture
def channels_on(db, seeded):
    """Email and a console SMS gateway, both switched on."""
    from apps.messaging.models import SmsProvider
    from apps.messaging.services import campaign_service

    row = campaign_service.channel_settings()
    row.email_enabled = True
    row.sms_enabled = True
    row.sms_provider = SmsProvider.CONSOLE
    row.sms_sender_id = "SCHOOL"
    row.save()
    return row


@pytest.fixture
def notice(db, seeded, admin_user, all_staff):
    from apps.messaging.services import announcement_service

    return announcement_service.post(
        title="Staff briefing Monday",
        body="<p>08:00 in the hall.</p>",
        segments=[all_staff],
        user=admin_user,
    )


@pytest.fixture
def send_now(django_capture_on_commit_callbacks):
    """
    Run the on-commit hook that hands a queued campaign to Celery.

    `queue()` defers `run_campaign.delay()` until after commit, so a worker can
    never pick the campaign up before its recipient rows are visible. A test
    transaction never commits, so the hook has to be run deliberately — which
    also means these tests prove the wiring rather than assuming it.
    """
    from contextlib import contextmanager

    @contextmanager
    def runner():
        with django_capture_on_commit_callbacks(execute=True):
            yield

    return runner
