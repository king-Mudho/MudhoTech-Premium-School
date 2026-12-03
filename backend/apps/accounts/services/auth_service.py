"""
Authentication business logic. Views orchestrate; this module decides.

BR-AUTH-001  Credentials are verified against a hashed password. Never plaintext.
BR-AUTH-002  Inactive accounts cannot log in.
BR-AUTH-003  Repeated failures lock the account for a configured window.
BR-AUTH-004  Reset tokens are single-use and expire.
BR-AUTH-005  Login/logout/reset responses never reveal whether a username exists.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PasswordResetToken, User

RESET_TOKEN_TTL_HOURS = 2


class AuthError(Exception):
    """Raised when authentication cannot proceed. `code` drives the API response."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass
class LoginResult:
    user: User


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def login(request, username, password):
    """
    Authenticate, enforcing lockout. Raises AuthError on any failure.

    ★ Module 28: every outcome is recorded, not only the successful ones.
    Legacy's `userlog` logged successes alone, so a run of failed attempts
    against an account left no trace — the one thing a login log exists to show.
    The recording never changes the outcome: `record_login` swallows its own
    failures.
    """
    from apps.accounts.models import LoginOutcome
    from apps.accounts.services import audit_service

    threshold = settings.ACCOUNT_LOCKOUT_THRESHOLD
    lock_minutes = settings.ACCOUNT_LOCKOUT_DURATION_MINUTES

    existing = User.objects.filter(username=username).first()

    if existing and existing.is_locked:
        audit_service.record_login(
            request=request, username=username,
            outcome=LoginOutcome.LOCKED, user=existing,
        )
        raise AuthError(
            "account_locked",
            "This account is temporarily locked. Try again later.",
        )

    user = authenticate(request, username=username, password=password)

    if user is None:
        if existing:
            existing.register_failed_login(threshold, lock_minutes)
        audit_service.record_login(
            request=request, username=username,
            outcome=LoginOutcome.BAD_CREDENTIALS, user=existing,
        )
        # BR-AUTH-005: identical message whether or not the username exists.
        raise AuthError("invalid_credentials", "Invalid username or password.")

    if not user.is_active:
        audit_service.record_login(
            request=request, username=username,
            outcome=LoginOutcome.INACTIVE, user=user,
        )
        raise AuthError(
            "account_disabled",
            "This account is disabled. Contact your administrator.",
        )

    user.reset_failed_logins(ip=_client_ip(request))
    audit_service.record_login(
        request=request, username=username,
        outcome=LoginOutcome.SUCCESS, user=user,
    )
    return LoginResult(user=user)


def _hash_token(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_password_reset(username_or_email):
    """
    Create a reset token. Returns (user, raw_token) or (None, None).

    Callers must respond identically either way — never leak account existence.
    """
    user = (
        User.objects.filter(username=username_or_email).first()
        or User.objects.filter(email__iexact=username_or_email).first()
    )
    if user is None or not user.is_active:
        return None, None

    raw = secrets.token_urlsafe(48)
    PasswordResetToken.objects.create(
        user=user,
        token_hash=_hash_token(raw),
        expires_at=timezone.now() + timedelta(hours=RESET_TOKEN_TTL_HOURS),
    )
    return user, raw


@transaction.atomic
def confirm_password_reset(raw_token, new_password):
    token = PasswordResetToken.objects.filter(token_hash=_hash_token(raw_token)).first()
    if token is None:
        raise AuthError("invalid_token", "This reset link is invalid or has expired.")

    # Serialize resets for the same account, including two different tokens.
    user = User.objects.select_for_update().get(pk=token.user_id)
    token.refresh_from_db()
    if not user.is_active or not token.is_usable:
        raise AuthError("invalid_token", "This reset link is invalid or has expired.")
    user.set_password(new_password)
    user.must_change_password = False
    user.failed_login_attempts = 0
    user.locked_until = None
    user.save(
        update_fields=[
            "password",
            "must_change_password",
            "failed_login_attempts",
            "locked_until",
        ]
    )

    token.used_at = timezone.now()
    token.save(update_fields=["used_at"])

    # Any other outstanding tokens for this user are now void.
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    return user


@transaction.atomic
def change_password(user, current_password, new_password):
    user = User.objects.select_for_update().get(pk=user.pk)
    if not user.check_password(current_password):
        raise AuthError("invalid_credentials", "Your current password is incorrect.")
    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(
        used_at=timezone.now()
    )
    return user
