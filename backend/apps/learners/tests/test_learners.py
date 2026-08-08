"""Learner, guardian and admission rules — BR-LRN-001..005, 010, 012."""

from datetime import date

import pytest
from django.db import transaction
from django.db.utils import IntegrityError

from apps.accounts.models import User
from apps.learners.models import Guardian, Learner, LearnerGuardian
from apps.learners.services import admission_service
from apps.schoolsettings.models import NumberSequence


# ---------------------------------------------------------------- BR-LRN-001


@pytest.mark.django_db
def test_admission_number_is_unique_at_the_database(learner):
    """
    BR-LRN-001 (Improve). Legacy validated admission_no with
    `is_unique[students.admission_no]` in the FORM only — there was no unique
    index, so two concurrent admissions could take the same number.
    """
    with pytest.raises(IntegrityError):
        Learner.objects.create(
            admission_no="ADM00001",
            first_name="Other",
            last_name="Learner",
            gender="male",
        )


@pytest.mark.django_db
def test_admission_number_is_allocated_from_a_sequence(seeded):
    """Legacy required the user to type it. Here it can be allocated."""
    first = admission_service.admit_learner(
        first_name="A", last_name="One", gender="male", create_login=False
    )
    second = admission_service.admit_learner(
        first_name="B", last_name="Two", gender="female", create_login=False
    )
    assert first.admission_no.startswith("ADM")
    assert first.admission_no != second.admission_no


@pytest.mark.django_db
def test_explicit_admission_number_is_respected(seeded):
    learner = admission_service.admit_learner(
        admission_no="LEGACY-77",
        first_name="C",
        last_name="Three",
        gender="male",
        create_login=False,
    )
    assert learner.admission_no == "LEGACY-77"


@pytest.mark.django_db
def test_duplicate_admission_number_is_refused_by_the_service(seeded, learner):
    with pytest.raises(admission_service.AdmissionError) as exc:
        admission_service.admit_learner(
            admission_no="ADM00001",
            first_name="D",
            last_name="Four",
            gender="male",
            create_login=False,
        )
    assert exc.value.code == "admission_no_taken"


# ---------------------------------------------------------------- BR-LRN-002


@pytest.mark.django_db
def test_learner_login_password_is_hashed(seeded):
    """
    BR-LRN-002 (Deprecate). Legacy stored a random 6-character password as
    PLAINTEXT in users.password — a varchar(50), too short even to hold a bcrypt
    hash.
    """
    learner = admission_service.admit_learner(
        first_name="E", last_name="Five", gender="female", create_login=True
    )
    assert learner.user is not None
    assert learner.user.user_type == "learner"
    # Hashed, and flagged for mandatory change.
    assert learner.user.password.startswith(("argon2", "pbkdf2", "md5"))
    assert learner.user.must_change_password is True


@pytest.mark.django_db
def test_learner_can_be_admitted_without_a_login(seeded):
    learner = admission_service.admit_learner(
        first_name="F", last_name="Six", gender="male", create_login=False
    )
    assert learner.user is None


@pytest.mark.django_db
def test_duplicate_usernames_are_avoided(seeded):
    User.objects.create_user(username="LADM00001", password="x")
    learner = admission_service.admit_learner(
        admission_no="ADM00001",
        first_name="G",
        last_name="Seven",
        gender="male",
        create_login=True,
    )
    assert learner.user.username != "LADM00001"


# ------------------------------------------------------------ BR-LRN-003/012


@pytest.mark.django_db
def test_guardian_is_a_first_class_record(guardian):
    """
    BR-LRN-003 (Improve). Legacy denormalised father/mother/guardian name,
    phone, occupation and photo into ~15 columns on `students`.
    """
    assert guardian.full_name == "Rudo Chikwati"


@pytest.mark.django_db
def test_first_guardian_becomes_primary_automatically(learner, guardian):
    link = admission_service.link_guardian(learner=learner, guardian=guardian)
    assert link.is_primary is True


@pytest.mark.django_db
def test_only_one_primary_guardian_per_learner(learner, guardian, db):
    admission_service.link_guardian(learner=learner, guardian=guardian, is_primary=True)
    second = Guardian.objects.create(first_name="Farai", last_name="Chikwati")

    # BR-LRN-012: promoting a new primary demotes the old one rather than failing.
    admission_service.link_guardian(learner=learner, guardian=second, is_primary=True)

    assert learner.guardian_links.filter(is_primary=True).count() == 1
    assert learner.primary_guardian == second


@pytest.mark.django_db
def test_primary_guardian_constraint_is_enforced_by_the_database(learner, guardian, db):
    LearnerGuardian.objects.create(learner=learner, guardian=guardian, is_primary=True)
    other = Guardian.objects.create(first_name="X", last_name="Y")
    with pytest.raises(IntegrityError):
        LearnerGuardian.objects.create(learner=learner, guardian=other, is_primary=True)


@pytest.mark.django_db
def test_a_guardian_cannot_be_linked_twice(learner, guardian):
    admission_service.link_guardian(learner=learner, guardian=guardian)
    with pytest.raises(admission_service.AdmissionError) as exc:
        admission_service.link_guardian(learner=learner, guardian=guardian)
    assert exc.value.code == "already_linked"


@pytest.mark.django_db
def test_a_guardian_can_have_several_learners(guardian, seeded):
    """Legacy achieved this by sharing one parent login via students.parent_id."""
    one = admission_service.admit_learner(
        first_name="One", last_name="Moyo", gender="male", create_login=False
    )
    two = admission_service.admit_learner(
        first_name="Two", last_name="Moyo", gender="female", create_login=False
    )
    admission_service.link_guardian(learner=one, guardian=guardian)
    admission_service.link_guardian(learner=two, guardian=guardian)
    assert guardian.learners.count() == 2


# ---------------------------------------------------------------- BR-LRN-005


@pytest.mark.django_db
def test_siblings_are_learners_sharing_a_guardian(guardian, seeded):
    """
    BR-LRN-005 (Improve). Legacy derived siblings from `students.parent_id`,
    while a `student_sibling` table sat entirely unused — no code references it.
    """
    one = admission_service.admit_learner(
        first_name="One", last_name="Ncube", gender="male", create_login=False
    )
    two = admission_service.admit_learner(
        first_name="Two", last_name="Ncube", gender="female", create_login=False
    )
    unrelated = admission_service.admit_learner(
        first_name="Solo", last_name="Dube", gender="male", create_login=False
    )
    admission_service.link_guardian(learner=one, guardian=guardian)
    admission_service.link_guardian(learner=two, guardian=guardian)

    assert list(one.siblings()) == [two]
    assert unrelated.siblings().count() == 0


# ---------------------------------------------------------------- BR-LRN-007


@pytest.mark.django_db
def test_withdrawing_a_learner_also_disables_their_login(seeded):
    """
    Legacy set is_active='no' and stamped disable_at, but left the portal login
    enabled — a withdrawn learner could still sign in.
    """
    learner = admission_service.admit_learner(
        first_name="H", last_name="Eight", gender="male", create_login=True
    )
    admission_service.set_learner_active(learner=learner, is_active=False)

    learner.refresh_from_db()
    learner.user.refresh_from_db()
    assert learner.is_active is False
    assert learner.deactivated_on is not None
    assert learner.user.is_active is False


@pytest.mark.django_db
def test_reactivating_clears_the_withdrawal_date(seeded):
    learner = admission_service.admit_learner(
        first_name="I", last_name="Nine", gender="female", create_login=True
    )
    admission_service.set_learner_active(learner=learner, is_active=False)
    admission_service.set_learner_active(learner=learner, is_active=True)
    learner.refresh_from_db()
    assert learner.is_active is True
    assert learner.deactivated_on is None


# ------------------------------------------------------------ soft delete


@pytest.mark.django_db
def test_learners_are_soft_deleted(learner):
    """Academic and financial history depends on a learner; never hard-delete."""
    learner_id = learner.pk
    learner.delete()
    assert not Learner.objects.filter(pk=learner_id).exists()
    assert Learner.all_objects.filter(pk=learner_id).exists()


# ---------------------------------------------------------------- BR-LRN-008


@pytest.mark.django_db
def test_dates_are_real_dates(learner):
    """BR-LRN-008: legacy stored dob and admission_date as varchar(100)."""
    assert isinstance(learner.date_of_birth, date)
    assert isinstance(learner.admitted_on, date)
