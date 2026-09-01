"""
User administration, and the security log.

★ MKS had no user administration screen, `Staff_model::checkLogin()` loaded only
the first of a user's roles, and `userlog` recorded only successful logins on a
screen with no permission check.
"""

import pytest
from django.utils import timezone

from apps.accounts.models import (
    AuditAction,
    AuditEvent,
    LoginEvent,
    LoginOutcome,
    Role,
    User,
)
from apps.accounts.services import audit_service, user_admin_service
from apps.accounts.services.user_admin_service import UserAdminError

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_user(db, seeded):
    user = User.objects.create_user(username="adm-28", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    return user


@pytest.fixture
def teacher_role(db, seeded):
    return Role.objects.get(code="teacher")


@pytest.fixture
def someone(db, seeded):
    return User.objects.create_user(username="someone", password="x")


# ------------------------------------------------------------ ★ creating


def test_creating_a_user(admin_user, teacher_role):
    user = user_admin_service.create_user(
        username="tendai",
        email="tendai@school.test",
        first_name="Tendai",
        last_name="Moyo",
        roles=[teacher_role],
        password="a-Long-Passphrase-9",
        actor=admin_user,
    )

    assert user.username == "tendai"
    assert list(user.roles.all()) == [teacher_role]
    assert user.check_password("a-Long-Passphrase-9")


def test_a_user_created_without_a_password_cannot_sign_in(admin_user):
    """
    Better than inventing a password and emailing it: the account exists and a
    reset must be issued before anybody can use it.
    """
    user = user_admin_service.create_user(username="nopass", actor=admin_user)

    assert user.has_usable_password() is False


def test_a_duplicate_username_is_refused(admin_user, someone):
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.create_user(username="SOMEONE", actor=admin_user)
    assert exc.value.code == "username_taken"


def test_a_duplicate_email_is_refused(admin_user):
    user_admin_service.create_user(
        username="first", email="shared@school.test", actor=admin_user
    )

    with pytest.raises(UserAdminError) as exc:
        user_admin_service.create_user(
            username="second", email="SHARED@school.test", actor=admin_user
        )
    assert exc.value.code == "email_taken"


def test_a_username_is_required(admin_user):
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.create_user(username="   ", actor=admin_user)
    assert exc.value.code == "username_required"


def test_a_weak_password_is_refused(admin_user):
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.create_user(
            username="weak", password="123", actor=admin_user
        )
    assert exc.value.code == "password_rejected"


# ------------------------------------------------------------- ★ the roles


def test_a_user_can_hold_more_than_one_role(admin_user, someone, teacher_role):
    """
    ★ Legacy's `checkLogin()` did `$record->roles = array($roles[0]->name => ...)`,
    so the second role a user held did nothing at all.
    """
    cashier = Role.objects.get(code="cashier")

    user_admin_service.set_roles(
        user=someone, roles=[teacher_role, cashier], actor=admin_user
    )

    assert someone.roles.count() == 2
    permissions = someone.get_permission_map()
    # Grants from both roles are present.
    assert "attendance.learner" in permissions
    assert "billing.payment" in permissions


def test_changing_roles_is_recorded(admin_user, someone, teacher_role):
    user_admin_service.set_roles(
        user=someone, roles=[teacher_role], actor=admin_user
    )

    event = AuditEvent.objects.get(action=AuditAction.ROLES_CHANGED)
    assert event.actor == admin_user
    assert event.target == someone
    assert "no roles → Teacher" in event.summary


def test_setting_the_same_roles_records_nothing(admin_user, someone, teacher_role):
    user_admin_service.set_roles(user=someone, roles=[teacher_role], actor=admin_user)
    AuditEvent.objects.all().delete()

    user_admin_service.set_roles(user=someone, roles=[teacher_role], actor=admin_user)

    assert AuditEvent.objects.count() == 0


def test_you_cannot_remove_your_own_administrative_access(admin_user, teacher_role):
    """★ BR-ADM-005. Nobody can lock themselves out."""
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.set_roles(
            user=admin_user, roles=[teacher_role], actor=admin_user
        )
    assert exc.value.code == "would_lock_yourself_out"
    assert admin_user.roles.filter(code="admin").exists()


def test_somebody_else_can_change_your_roles(admin_user, teacher_role, db, seeded):
    other = User.objects.create_user(username="adm-2", password="x")
    other.roles.add(Role.objects.get(code="admin"))

    user_admin_service.set_roles(
        user=admin_user, roles=[teacher_role], actor=other
    )

    assert list(admin_user.roles.all()) == [teacher_role]


# ---------------------------------------------------- ★ deactivating, never deleting


def test_deactivating_a_user(admin_user, someone):
    """
    ★ BR-ADM-004. Their name is on payments and journal entries, so the account
    is deactivated rather than destroyed.
    """
    user_admin_service.deactivate(
        user=someone, actor=admin_user, reason="Left the school"
    )

    someone.refresh_from_db()
    assert someone.is_active is False
    assert User.objects.filter(pk=someone.pk).exists()

    event = AuditEvent.objects.get(action=AuditAction.USER_DEACTIVATED)
    assert "Left the school" in event.summary


def test_you_cannot_deactivate_yourself(admin_user):
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.deactivate(user=admin_user, actor=admin_user)
    assert exc.value.code == "cannot_deactivate_yourself"


def test_deactivating_twice_is_refused(admin_user, someone):
    user_admin_service.deactivate(user=someone, actor=admin_user)
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.deactivate(user=someone, actor=admin_user)
    assert exc.value.code == "already_inactive"


def test_activating_clears_a_lockout_without_losing_the_last_ip(
    admin_user, someone
):
    """Reactivating vouches for the account; it does not erase its history."""
    someone.last_login_ip = "10.0.0.9"
    someone.failed_login_attempts = 5
    someone.locked_until = timezone.now() + timezone.timedelta(minutes=30)
    someone.is_active = False
    someone.save()

    user_admin_service.activate(user=someone, actor=admin_user)

    someone.refresh_from_db()
    assert someone.is_active is True
    assert someone.is_locked is False
    assert someone.failed_login_attempts == 0
    assert someone.last_login_ip == "10.0.0.9"


def test_unlocking_without_touching_the_password(admin_user, someone):
    someone.locked_until = timezone.now() + timezone.timedelta(minutes=30)
    someone.save()

    user_admin_service.unlock(user=someone, actor=admin_user)

    someone.refresh_from_db()
    assert someone.is_locked is False
    assert someone.check_password("x"), "the password is untouched"


def test_unlocking_an_unlocked_user_is_refused(admin_user, someone):
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.unlock(user=someone, actor=admin_user)
    assert exc.value.code == "not_locked"


def test_resetting_a_password_is_recorded(admin_user, someone):
    """Somebody other than the account holder now knows how to sign in as them."""
    user_admin_service.reset_password(
        user=someone, password="another-Long-One-7", actor=admin_user
    )

    someone.refresh_from_db()
    assert someone.check_password("another-Long-One-7")
    assert AuditEvent.objects.filter(action=AuditAction.PASSWORD_RESET).exists()


# ------------------------------------------------------------- ★ the login log


def test_a_successful_login_is_recorded(client, db, seeded):
    User.objects.create_user(username="signer", password="a-Long-Passphrase-9")

    client.post(
        "/api/v1/auth/login/",
        {"username": "signer", "password": "a-Long-Passphrase-9"},
        content_type="application/json",
    )

    event = LoginEvent.objects.get()
    assert event.outcome == LoginOutcome.SUCCESS
    assert event.username == "signer"
    assert event.succeeded is True


def test_a_failed_login_is_recorded(client, db, seeded):
    """
    ★ The defect this exists to fix. Legacy logged **only successes**, so a run
    of failed attempts against an account left no trace at all.
    """
    User.objects.create_user(username="signer", password="a-Long-Passphrase-9")

    client.post(
        "/api/v1/auth/login/",
        {"username": "signer", "password": "wrong"},
        content_type="application/json",
    )

    event = LoginEvent.objects.get()
    assert event.outcome == LoginOutcome.BAD_CREDENTIALS
    assert event.succeeded is False


def test_an_attempt_on_an_unknown_username_is_recorded(client, db, seeded):
    """The attempt happened, whether or not the account exists."""
    client.post(
        "/api/v1/auth/login/",
        {"username": "ghost", "password": "whatever"},
        content_type="application/json",
    )

    event = LoginEvent.objects.get()
    assert event.username == "ghost"
    assert event.user is None


def test_an_inactive_account_attempt_is_recorded(client, db, seeded):
    user = User.objects.create_user(
        username="gone", password="a-Long-Passphrase-9"
    )
    user.is_active = False
    user.save()

    client.post(
        "/api/v1/auth/login/",
        {"username": "gone", "password": "a-Long-Passphrase-9"},
        content_type="application/json",
    )

    # Django's authenticate() rejects an inactive user, so this reads as bad
    # credentials — the attempt is recorded either way, which is the point.
    assert LoginEvent.objects.count() == 1


def test_the_login_time_cannot_be_rewritten(client, db, seeded):
    """
    ★ Legacy's `login_datetime timestamp ... ON UPDATE current_timestamp()`
    rewrote itself whenever the row was touched.
    """
    User.objects.create_user(username="signer", password="a-Long-Passphrase-9")
    client.post(
        "/api/v1/auth/login/",
        {"username": "signer", "password": "a-Long-Passphrase-9"},
        content_type="application/json",
    )

    event = LoginEvent.objects.get()
    original = event.occurred_at

    event.user_agent = "changed"
    event.save()
    event.refresh_from_db()

    assert event.occurred_at == original


def test_repeated_failures_are_reportable(db, seeded, rf):
    """★ The question legacy's log could not be asked."""
    request = rf.post("/")
    for _ in range(4):
        audit_service.record_login(
            request=request, username="target", outcome=LoginOutcome.BAD_CREDENTIALS
        )
    audit_service.record_login(
        request=request, username="quiet", outcome=LoginOutcome.BAD_CREDENTIALS
    )

    result = audit_service.failed_attempts(threshold=3)

    assert result["total"] == 1
    assert result["rows"][0]["username"] == "target"
    assert result["rows"][0]["failures"] == 4
    assert result["rows"][0]["known_user"] is False


def test_successes_are_not_counted_as_failures(db, seeded, rf):
    request = rf.post("/")
    for _ in range(5):
        audit_service.record_login(
            request=request, username="fine", outcome=LoginOutcome.SUCCESS
        )

    assert audit_service.failed_attempts(threshold=1)["total"] == 0


def test_the_log_never_breaks_the_login(db, seeded, monkeypatch, client):
    """
    ★ BR-ADM-003. A login must not fail because the log could not be written —
    and a failed login must not succeed for the same reason.
    """
    User.objects.create_user(username="signer", password="a-Long-Passphrase-9")

    def explode(*args, **kwargs):
        raise RuntimeError("log is on fire")

    monkeypatch.setattr(LoginEvent.objects, "create", explode)

    response = client.post(
        "/api/v1/auth/login/",
        {"username": "signer", "password": "a-Long-Passphrase-9"},
        content_type="application/json",
    )

    assert response.status_code == 200


def test_a_forwarded_header_is_not_trusted_by_default(db, seeded, rf, settings):
    """
    A client can send `X-Forwarded-For` itself, so it is only believed when the
    deployment says it sits behind a proxy that sets it.
    """
    settings.USE_X_FORWARDED_FOR = False
    request = rf.post("/", HTTP_X_FORWARDED_FOR="1.2.3.4", REMOTE_ADDR="10.0.0.1")

    assert audit_service.client_ip(request) == "10.0.0.1"


def test_a_forwarded_header_is_used_when_configured(db, seeded, rf, settings):
    settings.USE_X_FORWARDED_FOR = True
    request = rf.post("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 5.6.7.8", REMOTE_ADDR="10.0.0.1")

    assert audit_service.client_ip(request) == "1.2.3.4"


# ------------------------------------------------------------ ★ the summary


def test_the_account_summary_counts_users_with_no_roles(admin_user, someone):
    """
    ★ An account with no role can sign in and do nothing — the state Teacher,
    Accountant and Librarian were all in, in the live MKS database.
    """
    result = user_admin_service.account_summary()

    assert result["active"] >= 2
    assert result["without_roles"] >= 1


def test_the_account_summary_counts_locked_accounts(admin_user, someone):
    someone.locked_until = timezone.now() + timezone.timedelta(minutes=10)
    someone.save()

    assert user_admin_service.account_summary()["locked"] == 1
