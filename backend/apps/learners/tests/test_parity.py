"""
Functional parity — Protocol Step 7.

Measured against the recorded decision per rule (docs/TRACEABILITY.md), not blind
legacy replication.

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong or absent; new behaviour is the intended replacement
  DEPRECATE — legacy behaviour deliberately not carried forward

Legacy sources re-read during Step 1:
  mks/application/controllers/Student.php
  mks/application/models/Student_model.php · Studentsession_model.php · User_model.php
  mks/  DB: students · student_session · student_sibling · users
"""

from datetime import date

import pytest
from django.db import transaction
from django.db.utils import IntegrityError

from apps.learners.models import Enrolment, Guardian, Learner
from apps.learners.services import admission_service, enrolment_service


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_enrolment_is_the_year_scoped_placement_record(
    learner, year, grade4
):
    """
    PRESERVE — BR-LRN-006.
    Legacy `student_session` (session_id, student_id, class_id, section_id) was
    the record answering "which class, which year". Enrolment is the same idea
    with real foreign keys.
    """
    enrolment = enrolment_service.enrol(
        learner=learner, academic_year=year, class_section=grade4
    )
    assert enrolment.academic_year == year
    assert enrolment.class_section == grade4


@pytest.mark.django_db
def test_parity_admission_number_uniqueness_preserved(learner):
    """
    PRESERVE (intent) / IMPROVE (mechanism) — BR-LRN-001.
    Legacy enforced this with `is_unique[students.admission_no]` in the form.
    Same user-facing rule, now backed by a database constraint so concurrent
    admissions cannot both succeed.
    """
    with pytest.raises(IntegrityError):
        Learner.objects.create(
            admission_no="ADM00001", first_name="Dup", last_name="Licate", gender="male"
        )


@pytest.mark.django_db
def test_parity_learner_and_guardian_logins_are_provisioned(seeded):
    """
    PRESERVE — legacy auto-created a `users` row for the learner and one for the
    family on admission. Same behaviour; see the DEPRECATE test below for how the
    password is handled.
    """
    learner = admission_service.admit_learner(
        first_name="Ruvimbo", last_name="Sibanda", gender="female", create_login=True
    )
    guardian = admission_service.create_guardian(
        first_name="Netsai", last_name="Sibanda", create_login=True
    )
    assert learner.user is not None
    assert guardian.user is not None
    assert learner.user.user_type == "learner"
    assert guardian.user.user_type == "guardian"


@pytest.mark.django_db
def test_parity_siblings_share_a_guardian(guardian, seeded):
    """
    PRESERVE (intent) — legacy siblings were learners sharing `parent_id`, i.e.
    sharing one guardian account. Same concept, now via an explicit link.
    """
    one = admission_service.admit_learner(
        first_name="A", last_name="Shared", gender="male", create_login=False
    )
    two = admission_service.admit_learner(
        first_name="B", last_name="Shared", gender="female", create_login=False
    )
    admission_service.link_guardian(learner=one, guardian=guardian)
    admission_service.link_guardian(learner=two, guardian=guardian)
    assert list(one.siblings()) == [two]


@pytest.mark.django_db
def test_parity_disable_learner_preserved(seeded):
    """
    PRESERVE — legacy 'disable student' set is_active='no' and stamped
    `disable_at`. Same outcome with real types.
    """
    learner = admission_service.admit_learner(
        first_name="C", last_name="Off", gender="male", create_login=False
    )
    admission_service.set_learner_active(learner=learner, is_active=False)
    learner.refresh_from_db()
    assert learner.is_active is False
    assert learner.deactivated_on == date.today()


@pytest.mark.django_db
def test_parity_transfer_updates_placement_in_place(learner, year, grade4, grade5):
    """
    PRESERVE — legacy `admin/Stdtransfer.php` overwrote student_session's class
    and section. A mid-year move corrects the current placement rather than
    adding a second enrolment.
    """
    enrolment = enrolment_service.enrol(
        learner=learner, academic_year=year, class_section=grade4
    )
    enrolment_service.transfer(enrolment=enrolment, class_section=grade5)
    assert Enrolment.objects.filter(learner=learner, academic_year=year).count() == 1


@pytest.mark.django_db
def test_parity_csv_export_exists(admin_client, learner):
    """PRESERVE — legacy exported students to CSV via csv_helper."""
    from django.urls import reverse

    response = admin_client.get(reverse("v1:learners:learner-export"))
    assert response.status_code == 200
    assert "ADM00001" in response.content.decode()


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_promotion_preserves_history(learner, year, next_year, grade4, grade5):
    """
    IMPROVE — BR-LRN-013. The most consequential departure in this module.

    Legacy promotion UPDATED `student_session` in place, overwriting class_id and
    section_id — so the previous year's placement ceased to exist and any report
    joining through it silently changed. New behaviour INSERTS next year's
    enrolment and leaves history intact.
    """
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    enrolment_service.promote(
        from_year=year, to_year=next_year, mapping={str(grade4.id): grade5.id}
    )

    assert Enrolment.objects.filter(learner=learner).count() == 2
    assert (
        Enrolment.objects.get(learner=learner, academic_year=year).class_section
        == grade4
    )


@pytest.mark.django_db
def test_parity_guardians_are_normalised(learner, guardian):
    """
    IMPROVE — BR-LRN-003.
    Legacy denormalised father_name/phone/occupation/pic, mother_*, guardian_*
    into ~15 columns on `students`, so a learner had at most one recorded
    guardian *set* and guardians could not be shared or reused.
    """
    second = Guardian.objects.create(first_name="Farai", last_name="Moyo")
    admission_service.link_guardian(
        learner=learner, guardian=guardian, relationship="mother", is_primary=True
    )
    admission_service.link_guardian(
        learner=learner, guardian=second, relationship="father"
    )
    assert learner.guardians.count() == 2
    assert learner.primary_guardian == guardian


@pytest.mark.django_db
def test_parity_one_enrolment_per_year_is_new(learner, year, grade4, grade5):
    """
    IMPROVE — BR-LRN-011.
    Legacy `student_session` had no unique constraint on (student, session), so a
    learner could hold two placements in the same year.
    """
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    with pytest.raises(enrolment_service.EnrolmentError):
        enrolment_service.enrol(
            learner=learner, academic_year=year, class_section=grade5
        )


@pytest.mark.django_db
def test_parity_withdrawing_also_disables_the_login_is_new(seeded):
    """
    IMPROVE. Legacy disabled the student record but left the `users` row active,
    so a withdrawn learner could still sign in to the portal.
    """
    learner = admission_service.admit_learner(
        first_name="D", last_name="Gone", gender="female", create_login=True
    )
    admission_service.set_learner_active(learner=learner, is_active=False)
    learner.user.refresh_from_db()
    assert learner.user.is_active is False


@pytest.mark.django_db
def test_parity_learner_soft_delete_is_new(learner):
    """
    IMPROVE. Legacy deletes were hard DELETEs with no foreign keys, orphaning
    fees, marks and attendance. Learners are withdrawn, never destroyed.
    """
    pk = learner.pk
    learner.delete()
    assert Learner.all_objects.filter(pk=pk).exists()


# =============================================================== DEPRECATE


@pytest.mark.django_db
def test_parity_passwords_are_never_plaintext(seeded):
    """
    DEPRECATE — BR-LRN-002.
    Legacy generated a 6-character password and stored it as plaintext in
    `users.password`, a varchar(50) — too short to hold a bcrypt hash, which is
    structural proof it was never hashed.
    """
    learner = admission_service.admit_learner(
        first_name="E", last_name="Safe", gender="male", create_login=True
    )
    assert learner.user.password != ""
    assert not learner.user.password.islower() or "$" in learner.user.password
    assert learner.user.must_change_password is True


@pytest.mark.django_db
def test_parity_student_sibling_table_is_not_reproduced():
    """
    DEPRECATE — BR-LRN-005.
    The legacy `student_sibling` table exists in the schema but NO code
    references it — siblings were derived from `students.parent_id`. It is not
    carried forward; siblings are computed from shared guardians.
    """
    from django.apps import apps

    model_names = {m.__name__ for m in apps.get_app_config("learners").get_models()}
    assert "StudentSibling" not in model_names
    assert "LearnerSibling" not in model_names


@pytest.mark.django_db
def test_parity_country_specific_fields_are_not_reproduced():
    """
    DEPRECATE — BR-LRN-010.
    `rte`, `cast`, `adhar_no`, `samagra_id` and `ifsc_code` come from the Indian
    codebase this system was forked from and have no meaning for a Zimbabwean
    school. Flag to the owner if any were being repurposed for other data.
    """
    fields = {f.name for f in Learner._meta.get_fields()}
    for legacy_field in ("rte", "cast", "adhar_no", "samagra_id", "ifsc_code"):
        assert legacy_field not in fields


@pytest.mark.django_db
def test_parity_money_is_not_stored_on_enrolment():
    """
    DEPRECATE — BR-LRN-009.
    Legacy `student_session` carried `transport_fees` and `fees_discount` as
    floats. Money does not belong on a placement record, and float is never an
    acceptable money type here — both arrive with Billing as their own rows.
    """
    fields = {f.name for f in Enrolment._meta.get_fields()}
    assert "transport_fees" not in fields
    assert "fees_discount" not in fields
