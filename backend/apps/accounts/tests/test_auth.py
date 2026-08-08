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
def test_password_reset_request_is_always_202(client, user):
    """BR-AUTH-005: unknown accounts must look identical to known ones."""
    for identifier in ("jdoe", "does-not-exist"):
        response = client.post(
            reverse("v1:accounts:password-reset"),
            {"username_or_email": identifier},
            format="json",
        )
        assert response.status_code == 202
