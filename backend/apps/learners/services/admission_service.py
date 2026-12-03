"""
Admission, login provisioning and guardian linkage.

BR-LRN-001  Admission numbers are unique and may be auto-allocated.
BR-LRN-002  Learner and guardian logins are provisioned with a hashed password.
BR-LRN-003  A guardian is a real record, linked many-to-many to learners.
BR-LRN-012  Exactly one primary guardian per learner.
"""

import secrets

from django.db import transaction

from apps.accounts.models import User, UserType
from apps.learners.models import Guardian, Learner, LearnerGuardian
from apps.schoolsettings.services import numbering_service


class AdmissionError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _temp_password():
    """
    A random initial password the holder must change on first sign-in.

    BR-LRN-002 (Deprecate). Legacy generated a 6-character lowercase+digit
    password (Role::get_random_password) and stored it as PLAINTEXT in
    `users.password` — a varchar(50), too short to hold a bcrypt hash, which is
    structural proof it was never hashed. Here it is hashed like any other
    password and flagged for mandatory change.
    """
    return secrets.token_urlsafe(9)


def allocate_admission_no():
    """BR-LRN-001: sequence-backed, so concurrent admissions cannot collide."""
    return numbering_service.allocate("admission_no")


@transaction.atomic
def admit_learner(
    *,
    admission_no=None,
    first_name,
    last_name,
    gender,
    date_of_birth=None,
    guardian=None,
    guardian_relationship="guardian",
    create_login=True,
    user=None,
    **extra,
):
    """
    Create a learner, optionally with a portal login and a primary guardian.

    Legacy `Student.php::create()` did this inline across ~120 lines: insert the
    student, insert a `users` row for the learner, then either reuse a sibling's
    parent login or create a new one and write `parent_id` back onto the student.
    """
    if not admission_no:
        admission_no = allocate_admission_no()

    if Learner.all_objects.filter(admission_no=admission_no).exists():
        raise AdmissionError(
            "admission_no_taken", f"Admission number {admission_no} is already in use."
        )

    learner = Learner.objects.create(
        admission_no=admission_no,
        first_name=first_name,
        last_name=last_name,
        gender=gender,
        date_of_birth=date_of_birth,
        created_by=user,
        updated_by=user,
        **extra,
    )

    if create_login:
        learner.user = _provision_login(
            username=f"L{admission_no}",
            user_type=UserType.LEARNER,
            first_name=first_name,
            last_name=last_name,
        )
        learner.save(update_fields=["user", "updated_at"])

    if guardian is not None:
        link_guardian(
            learner=learner,
            guardian=guardian,
            relationship=guardian_relationship,
            is_primary=True,
            user=user,
        )

    return learner


def _provision_login(*, username, user_type, first_name="", last_name=""):
    base = username
    suffix = 1
    while User.objects.filter(username=username).exists():
        suffix += 1
        username = f"{base}-{suffix}"

    account = User.objects.create_user(
        username=username,
        password=_temp_password(),
        user_type=user_type,
        first_name=first_name,
        last_name=last_name,
    )
    account.must_change_password = True
    account.save(update_fields=["must_change_password"])

    # Give the portal account the role that matches its type. Without this a
    # learner or guardian could sign in and hold nothing — the exact state
    # `seed_foundation`'s Teacher/Accountant/Librarian roles were built to leave
    # behind. The role code equals the user_type value ("learner"/"guardian").
    from apps.accounts.models import Role

    role = Role.objects.filter(code=user_type, is_active=True).first()
    if role is not None:
        account.roles.add(role)

    return account


@transaction.atomic
def create_guardian(*, first_name, last_name, create_login=False, user=None, **extra):
    guardian = Guardian.objects.create(
        first_name=first_name,
        last_name=last_name,
        created_by=user,
        updated_by=user,
        **extra,
    )
    if create_login:
        guardian.user = _provision_login(
            username=f"G{guardian.pk}",
            user_type=UserType.GUARDIAN,
            first_name=first_name,
            last_name=last_name,
        )
        guardian.save(update_fields=["user", "updated_at"])
    return guardian


@transaction.atomic
def provision_portal_login(*, person, password, actor, request=None):
    """Create a linked login exactly once, with an administrator-set temporary password."""
    from apps.accounts.models import AuditAction, Role
    from apps.accounts.services import audit_service

    model = type(person)
    person = model.objects.select_for_update().get(pk=person.pk)
    if not person.is_active:
        raise AdmissionError("inactive_person", "An inactive record cannot receive a portal login.")
    if person.user_id:
        raise AdmissionError("login_exists", "This person already has a portal login. Reset it in User Accounts if needed.")
    user_type = UserType.LEARNER if isinstance(person, Learner) else UserType.GUARDIAN
    if not Role.objects.filter(code=user_type, is_active=True).exists():
        raise AdmissionError("role_unavailable", "The required portal role is not configured or is inactive.")
    username = f"L{person.admission_no}" if user_type == UserType.LEARNER else f"G{person.pk}"
    account = _provision_login(username=username, user_type=user_type, first_name=person.first_name, last_name=person.last_name)
    account.set_password(password)
    account.must_change_password = True
    account.save(update_fields=["password", "must_change_password"])
    person.user = account
    person.updated_by = actor
    person.save(update_fields=["user", "updated_by", "updated_at"])
    audit_service.record(action=AuditAction.USER_CREATED, actor=actor, target=account,
                         summary=f"Created {account.username} as a linked {user_type} portal account.", request=request)
    return account


@transaction.atomic
def link_guardian(*, learner, guardian, relationship="guardian", is_primary=False, user=None):
    """
    BR-LRN-012: only one primary guardian per learner. Promoting a new primary
    demotes the previous one rather than failing on the unique constraint.
    """
    if LearnerGuardian.objects.filter(learner=learner, guardian=guardian).exists():
        raise AdmissionError(
            "already_linked", "That guardian is already linked to this learner."
        )

    if is_primary:
        LearnerGuardian.objects.filter(learner=learner, is_primary=True).update(
            is_primary=False
        )
    elif not learner.guardian_links.exists():
        # First guardian on a learner is the contact of record by default.
        is_primary = True

    return LearnerGuardian.objects.create(
        learner=learner,
        guardian=guardian,
        relationship=relationship,
        is_primary=is_primary,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def set_learner_active(*, learner, is_active, user=None):
    """
    Legacy 'disable student' set `is_active = 'no'` and stamped `disable_at`.
    Preserved, with real types — and the portal login is disabled with them,
    which legacy did not do.
    """
    from django.utils import timezone

    learner.is_active = is_active
    learner.deactivated_on = None if is_active else timezone.localdate()
    learner.updated_by = user
    learner.save(update_fields=["is_active", "deactivated_on", "updated_by", "updated_at"])

    if learner.user_id:
        learner.user.is_active = is_active
        learner.user.save(update_fields=["is_active"])

    return learner
