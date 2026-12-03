"""
Administering user accounts.

★ MKS had no user administration screen worth the name. Accounts were created as
a side effect of admitting a learner or hiring staff, roles were assigned by
editing a row, and **`Staff_model::checkLogin()` loaded only the first role**:

    $record->roles = array($roles[0]->name => ...);

so a user holding two roles silently exercised one. Blueprint §4.2 records the
consequence: Teacher, Accountant and Librarian carried **zero permission rows**
between them and could not work at all, and 269 grant rows pointed at role ids
that do not exist in `roles`.

BR-ADM-004  A user is never deleted; they are deactivated, because their name is
            on records that must keep making sense.
BR-ADM-005  Nobody can lock themselves out — you cannot deactivate yourself or
            remove your own last administrative role.
BR-ADM-006  Every change to who can do what is recorded.
"""

from __future__ import annotations

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import AuditAction, Role, User
from apps.accounts.services import audit_service


class UserAdminError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _roles_label(roles):
    return ", ".join(sorted(role.name for role in roles)) or "no roles"


def _clear_lockout(user, *, extra_fields=()):
    """
    Clear a lockout without touching `last_login_ip`.

    `User.reset_failed_logins()` takes an `ip` and defaults it to None, so
    calling it here would erase where the user last signed in from — which is
    exactly the sort of history an administrative action should not destroy.
    """
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save(
        update_fields=["failed_login_attempts", "locked_until", *extra_fields]
    )


@transaction.atomic
def create_user(
    *,
    username,
    email=None,
    first_name="",
    last_name="",
    user_type="staff",
    roles=(),
    password=None,
    actor=None,
    request=None,
) -> User:
    """
    Create an account. The password is validated against the project's rules,
    never stored in the clear, and never returned.
    """
    username = (username or "").strip()
    if not username:
        raise UserAdminError("username_required", "A user needs a username.")
    if User.objects.filter(username__iexact=username).exists():
        raise UserAdminError(
            "username_taken", f"{username} is already taken."
        )
    email = (email or "").strip() or None
    if email and User.objects.filter(email__iexact=email).exists():
        raise UserAdminError(
            "email_taken", f"{email} is already in use."
        )

    if password:
        _check_password(password)

    user = User.objects.create_user(
        username=username,
        email=email,
        password=password,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        user_type=user_type,
    )
    if not password:
        # No usable password: the account exists but cannot be signed into until
        # a reset is issued. Better than inventing one and emailing it.
        user.set_unusable_password()
        user.save(update_fields=["password"])

    roles = list(roles)
    if roles:
        user.roles.set(roles)

    audit_service.record(
        action=AuditAction.USER_CREATED,
        actor=actor,
        target=user,
        summary=f"Created {username} with {_roles_label(roles)}.",
        request=request,
    )
    return user


def _check_password(password):
    try:
        validate_password(password)
    except ValidationError as exc:
        raise UserAdminError("password_rejected", " ".join(exc.messages)) from exc


@transaction.atomic
def set_roles(*, user, roles, actor=None, request=None) -> User:
    """
    ★ BR-ADM-005/006. Replace a user's roles, recording the change.

    Legacy loaded only `$roles[0]`, so the second role a user held did nothing —
    and nothing anywhere recorded who granted what.
    """
    roles = list(roles)
    before = set(user.roles.all())
    after = set(roles)
    if before == after:
        return user

    if actor is not None and actor.pk == user.pk and not _keeps_admin(actor, after):
        raise UserAdminError(
            "would_lock_yourself_out",
            "You cannot remove your own administrative access. Ask another "
            "administrator to do it.",
        )

    user.roles.set(roles)
    audit_service.record(
        action=AuditAction.ROLES_CHANGED,
        actor=actor,
        target=user,
        summary=(
            f"{user.get_username()}: {_roles_label(before)} → {_roles_label(after)}."
        ),
        request=request,
    )
    return user


def _keeps_admin(user, roles) -> bool:
    """Whether this set of roles still lets somebody administer users."""
    if user.is_superuser:
        return True
    for role in roles:
        if role.is_superuser_role:
            return True
        if role.permissions.filter(
            module__code="administration.user", can_change=True
        ).exists():
            return True
    return False


@transaction.atomic
def deactivate(*, user, actor=None, request=None, reason="") -> User:
    """
    ★ BR-ADM-004. A user is deactivated, never deleted — their name is on
    payments, journal entries and marks, and those must keep making sense.
    """
    if actor is not None and actor.pk == user.pk:
        raise UserAdminError(
            "cannot_deactivate_yourself",
            "You cannot deactivate your own account.",
        )
    if not user.is_active:
        raise UserAdminError(
            "already_inactive", f"{user.get_username()} is already inactive."
        )

    user.is_active = False
    user.save(update_fields=["is_active"])
    audit_service.record(
        action=AuditAction.USER_DEACTIVATED,
        actor=actor,
        target=user,
        summary=(
            f"Deactivated {user.get_username()}."
            + (f" Reason: {reason.strip()}" if reason.strip() else "")
        ),
        request=request,
    )
    return user


@transaction.atomic
def activate(*, user, actor=None, request=None) -> User:
    if user.is_active:
        raise UserAdminError(
            "already_active", f"{user.get_username()} is already active."
        )
    user.is_active = True
    # Reactivating clears a lockout: the administrator has just vouched for them.
    _clear_lockout(user, extra_fields=["is_active"])
    audit_service.record(
        action=AuditAction.USER_ACTIVATED,
        actor=actor,
        target=user,
        summary=f"Activated {user.get_username()}.",
        request=request,
    )
    return user


@transaction.atomic
def reset_password(*, user, password, actor=None, request=None) -> User:
    """
    An administrator setting a password directly.

    Recorded as an audit event, because somebody other than the account holder
    now knows how to sign in as them.
    """
    _check_password(password)
    user.set_password(password)
    user.must_change_password = True
    _clear_lockout(user, extra_fields=["password", "must_change_password"])
    audit_service.record(
        action=AuditAction.PASSWORD_RESET,
        actor=actor,
        target=user,
        summary=f"Reset the password for {user.get_username()}.",
        request=request,
    )
    return user


def unlock(*, user, actor=None, request=None) -> User:
    """Clear a lockout without touching the password."""
    if not user.is_locked:
        raise UserAdminError(
            "not_locked", f"{user.get_username()} is not locked."
        )
    _clear_lockout(user)
    audit_service.record(
        action=AuditAction.USER_ACTIVATED,
        actor=actor,
        target=user,
        summary=f"Unlocked {user.get_username()}.",
        request=request,
    )
    return user


def account_summary():
    """What the administrator needs to see at a glance."""
    from django.db.models import Count, Q

    totals = User.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        inactive=Count("id", filter=Q(is_active=False)),
        locked=Count("id", filter=Q(locked_until__gt=timezone.now())),
    )
    # ★ An account with no role can sign in and do nothing — the state Teacher,
    # Accountant and Librarian were all in, in the live MKS database.
    totals["without_roles"] = (
        User.objects.filter(is_active=True, is_superuser=False)
        .annotate(role_count=Count("roles"))
        .filter(role_count=0)
        .count()
    )
    return totals
