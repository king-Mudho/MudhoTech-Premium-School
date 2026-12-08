"""
Staff onboarding and lifecycle.

BR-STF-001  Employee IDs are unique and may be auto-allocated.
BR-STF-003  A staff member always has a linked user account.
BR-STF-004  Staff may hold several roles.
BR-STF-006  Deactivating staff disables their login and records the leaving date.
            So does removing a staff record. Both are audited, and nobody
            switches off their own login.
BR-STF-007  Granting roles is account administration (`administration.user`
            change), audited, never part of the staff grant alone.
"""

import secrets

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import AuditAction, Role, User, UserType
from apps.accounts.services import audit_service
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


def may_grant_roles(user) -> bool:
    """BR-STF-007. Roles are granted by account administrators only."""
    return bool(
        user
        and (user.is_superuser or user.has_module_action("administration.user", "change"))
    )


def roles_for(role_codes):
    """The active roles named, or StaffError naming the ones that are not."""
    roles = list(Role.objects.filter(code__in=role_codes, is_active=True))
    missing = set(role_codes) - {r.code for r in roles}
    if missing:
        raise StaffError(
            "unknown_role", f"Unknown or inactive role(s): {', '.join(sorted(missing))}."
        )
    return roles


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
def set_staff_active(*, staff, is_active, left_on=None, user=None, request=None):
    """
    BR-STF-006. Legacy 'disable staff' flipped `staff.is_active` but left the
    linked account able to sign in, and `date_of_leaving` was NOT NULL so it
    always held a zero-date.
    """
    if not is_active and user is not None and staff.user_id == user.pk:
        raise StaffError(
            "cannot_deactivate_yourself",
            "You cannot switch off your own login. Ask another administrator.",
        )
    if not is_active and left_on and staff.joined_on and left_on < staff.joined_on:
        raise StaffError(
            "left_before_joining",
            f"{staff.full_name} joined on {staff.joined_on}; they cannot have left before.",
        )
    login_changed = staff.user.is_active != is_active
    staff.is_active = is_active
    staff.left_on = None if is_active else (left_on or timezone.localdate())
    staff.updated_by = user
    staff.save(update_fields=["is_active", "left_on", "updated_by", "updated_at"])

    staff.user.is_active = is_active
    staff.user.save(update_fields=["is_active"])
    if login_changed:
        audit_service.record(
            action=AuditAction.USER_ACTIVATED if is_active else AuditAction.USER_DEACTIVATED,
            actor=user,
            target=staff.user,
            summary=(
                f"{'Reinstated' if is_active else 'Marked as left'} staff member "
                f"{staff.employee_id}; login {'enabled' if is_active else 'disabled'}."
            ),
            request=request,
        )
    return staff


@transaction.atomic
def remove_staff(*, staff, user=None, request=None):
    """BR-STF-006. A removed staff record is marked left first, closing the login."""
    if staff.is_active or staff.user.is_active:
        set_staff_active(staff=staff, is_active=False, user=user, request=request)
    staff.delete(deleted_by=user)
