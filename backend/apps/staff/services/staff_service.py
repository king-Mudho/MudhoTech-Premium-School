"""
Staff onboarding and lifecycle.

BR-STF-001  Employee IDs are unique and may be auto-allocated.
BR-STF-003  A staff member always has a linked user account.
BR-STF-004  Staff may hold several roles.
BR-STF-006  Deactivating staff disables their login and records the leaving date.
"""

import secrets

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User, UserType
from apps.schoolsettings.services import numbering_service
from apps.staff.models import StaffProfile


class StaffError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def allocate_employee_id():
    return numbering_service.allocate("employee_id")


@transaction.atomic
def onboard_staff(
    *,
    first_name,
    last_name,
    email=None,
    employee_id=None,
    username=None,
    role_codes=(),
    user=None,
    **profile_fields,
):
    """
    Create a staff member: a user account plus their profile, in one transaction.

    Legacy `admin/Staff.php::create()` inserted the staff row, hashed a password
    onto it, and separately inserted `staff_roles` — with the employee id typed
    by hand and validated by a callback.
    """
    if not employee_id:
        employee_id = allocate_employee_id()

    if StaffProfile.all_objects.filter(employee_id=employee_id).exists():
        raise StaffError(
            "employee_id_taken", f"Employee ID {employee_id} is already in use."
        )

    account = _provision_account(
        username=username or employee_id,
        first_name=first_name,
        last_name=last_name,
        email=email,
    )

    if role_codes:
        assign_roles(user_account=account, role_codes=role_codes)

    return StaffProfile.objects.create(
        user=account,
        employee_id=employee_id,
        created_by=user,
        updated_by=user,
        **profile_fields,
    )


def _provision_account(*, username, first_name, last_name, email=None):
    base = username
    suffix = 1
    while User.objects.filter(username=username).exists():
        suffix += 1
        username = f"{base}-{suffix}"

    if email and User.objects.filter(email__iexact=email).exists():
        raise StaffError("email_taken", f"{email} is already used by another account.")

    account = User.objects.create_user(
        username=username,
        email=email or None,
        password=secrets.token_urlsafe(9),
        user_type=UserType.STAFF,
        first_name=first_name,
        last_name=last_name,
    )
    account.must_change_password = True
    account.save(update_fields=["must_change_password"])
    return account


@transaction.atomic
def assign_roles(*, user_account, role_codes):
    """
    BR-STF-004. Legacy loaded only the first role at login, so a staff member
    who was both a Teacher and an HR Officer silently lost one of them.
    """
    roles = list(Role.objects.filter(code__in=role_codes, is_active=True))
    missing = set(role_codes) - {r.code for r in roles}
    if missing:
        raise StaffError(
            "unknown_role", f"Unknown or inactive role(s): {', '.join(sorted(missing))}."
        )
    user_account.roles.set(roles)
    return roles


@transaction.atomic
def set_staff_active(*, staff, is_active, left_on=None, user=None):
    """
    BR-STF-006. Legacy 'disable staff' flipped `staff.is_active` but left the
    linked account able to sign in, and `date_of_leaving` was NOT NULL so it
    always held a zero-date.
    """
    staff.is_active = is_active
    staff.left_on = None if is_active else (left_on or timezone.localdate())
    staff.updated_by = user
    staff.save(update_fields=["is_active", "left_on", "updated_by", "updated_at"])

    staff.user.is_active = is_active
    staff.user.save(update_fields=["is_active"])
    return staff
