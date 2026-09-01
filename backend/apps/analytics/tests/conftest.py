from datetime import date
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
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
def make_learner(db, year, grade4):
    """`make_learner(1)` → an enrolled learner. Cheap enough to make twenty."""
    counter = {"n": 0}

    def _make(seq=None, class_section=None):
        counter["n"] += 1
        n = seq if seq is not None else counter["n"]
        learner = Learner.objects.create(
            admission_no=f"ADM-BI-{n:04d}",
            first_name=f"Learner{n}",
            last_name="Test",
            gender="female",
        )
        return Enrolment.objects.create(
            learner=learner,
            academic_year=year,
            class_section=class_section or grade4,
            roll_no=f"{n:02d}",
        )

    return _make


@pytest.fixture
def attendance_types(db, seeded):
    from apps.attendance.models import AttendanceType

    return {
        "present": AttendanceType.objects.filter(
            counts_as_absence=False, is_excluded_from_rate=False, is_active=True
        ).first(),
        "absent": AttendanceType.objects.filter(
            counts_as_absence=True, is_excluded_from_rate=False, is_active=True
        ).first(),
    }


@pytest.fixture
def mark_attendance(attendance_types):
    """`mark_attendance(enrolment, present=8, absent=2)` from a fixed start."""
    from datetime import timedelta

    from apps.attendance.models import LearnerAttendance

    def _mark(enrolment, *, present=0, absent=0, start=date(2026, 3, 2)):
        day = start
        for _ in range(present):
            LearnerAttendance.objects.create(
                enrolment=enrolment, date=day,
                attendance_type=attendance_types["present"],
            )
            day += timedelta(days=1)
        for _ in range(absent):
            LearnerAttendance.objects.create(
                enrolment=enrolment, date=day,
                attendance_type=attendance_types["absent"],
            )
            day += timedelta(days=1)

    return _mark


@pytest.fixture
def exam_paper(db, seeded, year, grade4):
    from apps.academics.models import Subject
    from apps.examinations.models import Exam, ExamPaper

    exam = Exam.objects.create(name="Term 1", academic_year=year)
    subject = Subject.objects.create(name="Mathematics", code="MATH")
    return ExamPaper.objects.create(
        exam=exam, class_section=grade4, subject=subject,
        full_marks=Decimal("100.00"), pass_marks=Decimal("40.00"),
        date_of_exam=date(2026, 3, 5),
    )


@pytest.fixture
def record_mark(exam_paper):
    from apps.examinations.models import ExamResult

    def _record(enrolment, score, paper=None):
        return ExamResult.objects.create(
            paper=paper or exam_paper,
            enrolment=enrolment,
            marks_obtained=Decimal(str(score)),
            was_present=True,
        )

    return _record


# ------------------------------------------------------------------- clients


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_user(db, seeded):
    user = User.objects.create_user(username="bi-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    return user


@pytest.fixture
def admin_client(admin_user):
    return _client(admin_user)


@pytest.fixture
def teacher_user(db, seeded):
    """Holds no `reporting.bi` grant — the fail-closed case."""
    user = User.objects.create_user(username="bi-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return user


@pytest.fixture
def teacher_client(teacher_user):
    return _client(teacher_user)


@pytest.fixture
def bi_only_user(db, seeded):
    """
    Holds `reporting.bi` and nothing else.

    ★ The case that matters: the BI grant must not be a back door to the fee
    ledger. Legacy's BI suite checked nothing at all.
    """
    from apps.accounts.models import PermissionModule, RolePermission

    user = User.objects.create_user(username="bi-only", password="x")
    role = Role.objects.create(code="bi_only", name="BI Only", is_active=True)
    RolePermission.objects.create(
        role=role,
        module=PermissionModule.objects.get(code="reporting.bi"),
        can_view=True,
    )
    user.roles.add(role)
    return user


@pytest.fixture
def bi_only_client(bi_only_user):
    return _client(bi_only_user)
