"""Auth behaviour — BR-AUTH-001..005 (docs/MASTER_BLUEPRINT.md §9)."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="jdoe", email="jdoe@example.com", password="Correct-Horse-9"
    )


@pytest.mark.django_db
def test_login_succeeds_and_returns_permission_map(client, user):
    """BR-AUTH-001: password is verified against a hash, never plaintext."""
    response = client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "Correct-Horse-9"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["username"] == "jdoe"
    assert "permissions" in response.data
    # No role assigned yet, so nothing is granted.
    assert response.data["permissions"] == {}


@pytest.mark.django_db
def test_password_is_hashed_not_stored_plaintext(user):
    """The legacy system compared WHERE password = <raw input>. Never again."""
    user.refresh_from_db()
    assert user.password != "Correct-Horse-9"
    assert user.check_password("Correct-Horse-9")


@pytest.mark.django_db
def test_login_with_bad_password_returns_401_not_200(client, user):
    """MKS returned HTTP 200 with an HTML body for failures. We return 401 JSON."""
    response = client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "wrong"},
        format="json",
    )
    assert response.status_code == 401
    assert response.data["error"]["code"] == "invalid_credentials"


@pytest.mark.django_db
def test_login_does_not_reveal_whether_username_exists(client, user):
    """BR-AUTH-005."""
    known = client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "wrong"},
        format="json",
    )
    unknown = client.post(
        reverse("v1:accounts:login"),
        {"username": "nobody-here", "password": "wrong"},
        format="json",
    )
    assert known.status_code == unknown.status_code == 401
    assert known.data["error"]["message"] == unknown.data["error"]["message"]


@pytest.mark.django_db
def test_inactive_account_cannot_log_in(client, user):
    """BR-AUTH-002."""
    user.is_active = False
    user.save(update_fields=["is_active"])
    response = client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "Correct-Horse-9"},
        format="json",
    )
    # Django's ModelBackend rejects inactive users, so this surfaces as 401.
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_account_locks_after_repeated_failures(client, user, settings):
    """BR-AUTH-003 — MKS had no lockout at all."""
    settings.ACCOUNT_LOCKOUT_THRESHOLD = 3
    for _ in range(3):
        client.post(
            reverse("v1:accounts:login"),
            {"username": "jdoe", "password": "wrong"},
            format="json",
        )

    user.refresh_from_db()
    assert user.is_locked

    # Even the correct password is refused while locked.
    response = client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "Correct-Horse-9"},
        format="json",
    )
    assert response.status_code == 423
    assert response.data["error"]["code"] == "account_locked"


@pytest.mark.django_db
def test_successful_login_clears_failed_attempts(client, user):
    client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "wrong"},
        format="json",
    )
    user.refresh_from_db()
    assert user.failed_login_attempts == 1

    client.post(
        reverse("v1:accounts:login"),
        {"username": "jdoe", "password": "Correct-Horse-9"},
        format="json",
    )
    user.refresh_from_db()
    assert user.failed_login_attempts == 0


@pytest.mark.django_db
def test_me_requires_authentication(client):
    response = client.get(reverse("v1:accounts:me"))
    assert response.status_code in (401, 403)
    assert "error" in response.data


@pytest.mark.django_db
def test_logout_ends_the_session(client, user):
    client.force_authenticate(user=user)
    assert client.post(reverse("v1:accounts:logout")).status_code == 204


@pytest.mark.django_db
def test_browser_session_login_and_logout_with_csrf(user):
    client = APIClient(enforce_csrf_checks=True)
    assert client.get(reverse("v1:accounts:me")).status_code in (401, 403)
    assert client.get(reverse("v1:accounts:csrf")).status_code == 200
    response = client.post(reverse("v1:accounts:login"), {
        "username": user.username, "password": "Correct-Horse-9",
    }, format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert response.status_code == 200
    assert client.get(reverse("v1:accounts:me")).data["username"] == user.username
    response = client.post(reverse("v1:accounts:logout"), format="json",
                           HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert response.status_code == 204
    assert client.get(reverse("v1:accounts:me")).status_code in (401, 403)


@pytest.mark.django_db
def test_temporary_password_restricts_api_until_changed(user):
    user.must_change_password = True
    user.save(update_fields=["must_change_password"])
    client = APIClient(enforce_csrf_checks=True)
    client.get(reverse("v1:accounts:csrf"))
    response = client.post(reverse("v1:accounts:login"), {
        "username": user.username, "password": "Correct-Horse-9",
    }, format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert response.status_code == 200
    assert response.data["must_change_password"] is True
    blocked = client.get("/api/v1/learners/learners/")
    assert blocked.status_code == 403
    assert blocked.data["error"]["code"] == "password_change_required"
    assert client.get(reverse("v1:accounts:me")).status_code == 200
    changed = client.post(reverse("v1:accounts:password-change"), {
        "current_password": "Correct-Horse-9", "new_password": "An0ther-Str0ng-Pw",
    }, format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert changed.status_code == 204
    assert client.get(reverse("v1:accounts:me")).data["must_change_password"] is False
    # The normal module permission check, rather than the temporary-password
    # restriction, now decides access.
    response = client.get("/api/v1/learners/learners/")
    assert response.data.get("error", {}).get("code") != "password_change_required"


def test_api_schema_describes_session_authentication():
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator().get_schema(request=None, public=True)
    assert {"cookieAuth": []} in schema["paths"]["/api/v1/billing/invoices/"]["get"]["security"]
    assert schema["components"]["securitySchemes"]["cookieAuth"]["in"] == "cookie"
    assert not schema["paths"]["/api/v1/auth/login/"]["post"].get("security")


@pytest.mark.django_db
def test_password_change_requires_correct_current_password(client, user):
    client.force_authenticate(user=user)
    response = client.post(
        reverse("v1:accounts:password-change"),
        {"current_password": "nope", "new_password": "An0ther-Str0ng-Pw"},
        format="json",
    )
    assert response.status_code == 401
    assert response.data["error"]["code"] == "invalid_credentials"


@pytest.mark.django_db
def test_password_change_succeeds(client, user):
    client.force_authenticate(user=user)
    response = client.post(
        reverse("v1:accounts:password-change"),
        {"current_password": "Correct-Horse-9", "new_password": "An0ther-Str0ng-Pw"},
        format="json",
    )
    assert response.status_code == 204
    user.refresh_from_db()
    assert user.check_password("An0ther-Str0ng-Pw")


@pytest.mark.django_db
def test_password_reset_is_single_use_and_resets(client, user):
    """BR-AUTH-004."""
    from apps.accounts.services import auth_service

    _, raw = auth_service.issue_password_reset("jdoe")
    assert raw

    first = client.post(
        reverse("v1:accounts:password-reset-confirm"),
        {"token": raw, "new_password": "Brand-New-Pw-77"},
        format="json",
    )
    assert first.status_code == 204
    user.refresh_from_db()
    assert user.check_password("Brand-New-Pw-77")

    second = client.post(
        reverse("v1:accounts:password-reset-confirm"),
        {"token": raw, "new_password": "Yet-Another-Pw-88"},
        format="json",
    )
    assert second.status_code == 400
    assert second.data["error"]["code"] == "invalid_token"


@pytest.mark.django_db
def test_expired_reset_token_cannot_change_password(client, user):
    from datetime import timedelta
    from django.utils import timezone
    from apps.accounts.models import PasswordResetToken
    from apps.accounts.services import auth_service

    _, raw = auth_service.issue_password_reset(user.username)
    PasswordResetToken.objects.filter(user=user).update(expires_at=timezone.now() - timedelta(seconds=1))
    response = client.post(reverse("v1:accounts:password-reset-confirm"), {"token": raw, "new_password": "Another-Test-Pass-93"}, format="json")
    assert response.status_code == 400
    assert response.data["error"]["code"] == "invalid_token"
    user.refresh_from_db()
    assert user.check_password("Correct-Horse-9")


@pytest.mark.django_db
def test_password_reset_request_is_always_202(client, user):
    """BR-AUTH-005: unknown accounts must look identical to known ones."""
    messages = []
    for identifier in ("jdoe", "does-not-exist"):
        response = client.post(
            reverse("v1:accounts:password-reset"),
            {"username_or_email": identifier},
            format="json",
        )
        assert response.status_code == 202
        messages.append(response.data["detail"])
    assert messages == ["If an eligible account exists, check for reset instructions or contact an administrator."] * 2


@pytest.mark.django_db
def test_password_change_invalidates_existing_reset_tokens(client, user):
    from apps.accounts.services import auth_service

    _, token = auth_service.issue_password_reset(user.username)
    client.force_authenticate(user=user)
    response = client.post(reverse("v1:accounts:password-change"), {
        "current_password": "Correct-Horse-9", "new_password": "An0ther-Str0ng-Pw",
    }, format="json")
    assert response.status_code == 204
    client.force_authenticate(user=None)
    response = client.post(reverse("v1:accounts:password-reset-confirm"), {
        "token": token, "new_password": "Brand-New-Pw-77",
    }, format="json")
    assert response.status_code == 400
    user.refresh_from_db()
    assert user.check_password("An0ther-Str0ng-Pw")


@pytest.mark.django_db
def test_reset_token_cannot_change_a_deactivated_account(client, user):
    from apps.accounts.services import auth_service

    _, token = auth_service.issue_password_reset(user.username)
    user.is_active = False
    user.save(update_fields=["is_active"])
    response = client.post(reverse("v1:accounts:password-reset-confirm"), {
        "token": token, "new_password": "Brand-New-Pw-77",
    }, format="json")
    assert response.status_code == 400
    user.refresh_from_db()
    assert user.check_password("Correct-Horse-9")


def test_failed_logins_counted_from_stale_copies_are_not_lost(user, settings):
    """
    BR-AUTH-003. Two attempts that loaded the account at the same moment each
    count; otherwise parallel guesses would all record "1" and never lock.
    """
    first = User.objects.get(pk=user.pk)
    second = User.objects.get(pk=user.pk)
    first.register_failed_login(threshold=2, lock_minutes=15)
    second.register_failed_login(threshold=2, lock_minutes=15)
    user.refresh_from_db()
    assert user.failed_login_attempts == 2
    assert user.is_locked


@pytest.mark.django_db(transaction=True)
def test_parallel_wrong_passwords_still_lock_the_account(settings):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections, connections
    from django.test import RequestFactory

    from apps.accounts.services import auth_service

    settings.ACCOUNT_LOCKOUT_THRESHOLD = 5
    target = User.objects.create_user(username="parallel_target", password="Synthetic-Pass-77")
    barrier = Barrier(5, timeout=10)

    def guess(_):
        close_old_connections()
        try:
            request = RequestFactory().post("/api/v1/auth/login/")
            barrier.wait()
            try:
                auth_service.login(request, "parallel_target", "wrong-guess")
            except auth_service.AuthError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(guess, range(5)))
    target.refresh_from_db()
    assert target.failed_login_attempts == 5
    assert target.is_locked
