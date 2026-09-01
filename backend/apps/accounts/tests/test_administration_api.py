"""
Administration over HTTP.

★ Legacy's `admin/Userlog.php` — the screen showing every user's email, IP
address and user agent — has **no permission check across its two methods**,
while the `user_log` code exists in the database and is checked by nothing.
"""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import AuditEvent, LoginOutcome, Role, User

pytestmark = pytest.mark.django_db

BASE = "/api/v1/auth"


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="adm-api", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    return _client(user)


@pytest.fixture
def admin_user(admin_client):
    return User.objects.get(username="adm-api")


@pytest.fixture
def teacher_client(db, seeded):
    """Holds no `administration.*` grant — the fail-closed case."""
    user = User.objects.create_user(username="tch-api", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return _client(user)


@pytest.fixture
def someone(db, seeded):
    return User.objects.create_user(username="someone-api", password="x")


# ------------------------------------------------------------- ★ the users


def test_listing_users(admin_client, someone):
    response = admin_client.get(f"{BASE}/users/")

    assert response.status_code == 200
    usernames = {row["username"] for row in response.json()["results"]}
    assert "someone-api" in usernames


def test_a_user_row_never_carries_the_password(admin_client, someone):
    row = next(
        r for r in admin_client.get(f"{BASE}/users/").json()["results"]
        if r["username"] == "someone-api"
    )

    assert "password" not in row
    for field in row:
        assert "password" not in field or field == "must_change_password"


def test_a_user_with_no_roles_is_flagged(admin_client, someone):
    """★ An account that can sign in and do nothing."""
    row = next(
        r for r in admin_client.get(f"{BASE}/users/").json()["results"]
        if r["username"] == "someone-api"
    )

    assert row["has_no_roles"] is True


def test_the_account_summary(admin_client, someone):
    response = admin_client.get(f"{BASE}/users/summary/")

    assert response.status_code == 200
    assert response.json()["without_roles"] >= 1


def test_creating_a_user(admin_client, db, seeded):
    teacher = Role.objects.get(code="teacher")

    response = admin_client.post(
        f"{BASE}/users/create/",
        {
            "username": "rudo",
            "email": "rudo@school.test",
            "first_name": "Rudo",
            "roles": [teacher.pk],
            "password": "a-Long-Passphrase-9",
        },
        format="json",
    )

    assert response.status_code == 201, response.json()
    assert response.json()["role_names"] == ["Teacher"]
    assert "password" not in response.json()


def test_a_duplicate_username_is_a_conflict(admin_client, someone):
    response = admin_client.post(
        f"{BASE}/users/create/", {"username": "someone-api"}, format="json"
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "username_taken"


def test_a_weak_password_is_a_bad_request(admin_client, db, seeded):
    response = admin_client.post(
        f"{BASE}/users/create/",
        {"username": "weak-api", "password": "123"},
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "password_rejected"


def test_setting_roles(admin_client, someone):
    teacher = Role.objects.get(code="teacher")

    response = admin_client.post(
        f"{BASE}/users/{someone.pk}/roles/", {"roles": [teacher.pk]}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["role_names"] == ["Teacher"]


def test_you_cannot_remove_your_own_admin_role(admin_client, admin_user, db, seeded):
    teacher = Role.objects.get(code="teacher")

    response = admin_client.post(
        f"{BASE}/users/{admin_user.pk}/roles/", {"roles": [teacher.pk]}, format="json"
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "would_lock_yourself_out"


def test_deactivating_a_user(admin_client, someone):
    response = admin_client.post(
        f"{BASE}/users/{someone.pk}/deactivate/",
        {"reason": "Left the school"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False


def test_you_cannot_deactivate_yourself(admin_client, admin_user):
    response = admin_client.post(f"{BASE}/users/{admin_user.pk}/deactivate/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "cannot_deactivate_yourself"


def test_activating_a_user(admin_client, someone):
    admin_client.post(f"{BASE}/users/{someone.pk}/deactivate/")

    response = admin_client.post(f"{BASE}/users/{someone.pk}/activate/")

    assert response.status_code == 200
    assert response.json()["is_active"] is True


def test_resetting_a_password(admin_client, someone):
    response = admin_client.post(
        f"{BASE}/users/{someone.pk}/reset-password/",
        {"password": "another-Long-One-7"},
        format="json",
    )

    assert response.status_code == 200
    someone.refresh_from_db()
    assert someone.check_password("another-Long-One-7")


def test_a_user_cannot_be_deleted_through_the_api(admin_client, someone):
    """★ BR-ADM-004. Their name is on records that must keep making sense."""
    assert admin_client.delete(f"{BASE}/users/{someone.pk}/").status_code == 405


def test_a_teacher_cannot_administer_users(teacher_client, someone):
    """`HasModulePermission` fails closed."""
    assert teacher_client.get(f"{BASE}/users/").status_code == 403
    assert (
        teacher_client.post(f"{BASE}/users/{someone.pk}/deactivate/").status_code
        == 403
    )


def test_an_anonymous_caller_is_refused(someone):
    response = APIClient().get(f"{BASE}/users/")
    assert response.status_code in (401, 403)


# ---------------------------------------------------------- ★ the login log


def test_the_login_log(admin_client, client, db, seeded):
    User.objects.create_user(username="signer-api", password="a-Long-Passphrase-9")
    client.post(
        f"{BASE}/login/",
        {"username": "signer-api", "password": "wrong"},
        content_type="application/json",
    )

    response = admin_client.get(f"{BASE}/login-events/")

    assert response.status_code == 200
    rows = response.json()["results"]
    assert rows[0]["username"] == "signer-api"
    assert rows[0]["outcome"] == "bad_credentials"
    assert rows[0]["succeeded"] is False


def test_the_login_log_filters_by_outcome(admin_client, client, db, seeded):
    User.objects.create_user(username="signer-api", password="a-Long-Passphrase-9")
    client.post(
        f"{BASE}/login/",
        {"username": "signer-api", "password": "wrong"},
        content_type="application/json",
    )
    client.post(
        f"{BASE}/login/",
        {"username": "signer-api", "password": "a-Long-Passphrase-9"},
        content_type="application/json",
    )

    response = admin_client.get(f"{BASE}/login-events/?outcome=success")

    assert len(response.json()["results"]) == 1


def test_repeated_failures(admin_client, client, db, seeded):
    """★ The report legacy's log could not produce."""
    for _ in range(4):
        client.post(
            f"{BASE}/login/",
            {"username": "target-api", "password": "wrong"},
            content_type="application/json",
        )

    response = admin_client.get(f"{BASE}/login-events/failed/?threshold=3")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["rows"][0]["username"] == "target-api"
    assert body["rows"][0]["failures"] == 4


def test_a_bad_threshold_is_refused(admin_client, db, seeded):
    response = admin_client.get(f"{BASE}/login-events/failed/?threshold=lots")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_threshold"


def test_a_login_event_cannot_be_created_through_the_api(admin_client, db, seeded):
    """Append-only: written by the login path, never by a caller."""
    assert (
        admin_client.post(f"{BASE}/login-events/", {}, format="json").status_code
        == 405
    )


def test_a_teacher_cannot_read_the_login_log(teacher_client, db, seeded):
    """
    ★ Legacy's screen showed every user's email, IP and user agent with no check
    at all.
    """
    assert teacher_client.get(f"{BASE}/login-events/").status_code == 403


# ---------------------------------------------------------- ★ the audit log


def test_the_audit_log(admin_client, someone, db, seeded):
    teacher = Role.objects.get(code="teacher")
    admin_client.post(
        f"{BASE}/users/{someone.pk}/roles/", {"roles": [teacher.pk]}, format="json"
    )

    response = admin_client.get(f"{BASE}/audit-events/")

    assert response.status_code == 200
    rows = response.json()["results"]
    assert rows[0]["action"] == "roles_changed"
    assert "Teacher" in rows[0]["summary"]
    assert rows[0]["actor_label"]


def test_the_audit_log_filters_by_action(admin_client, someone, db, seeded):
    admin_client.post(f"{BASE}/users/{someone.pk}/deactivate/")
    admin_client.post(f"{BASE}/users/{someone.pk}/activate/")

    response = admin_client.get(f"{BASE}/audit-events/?action=user_deactivated")

    assert len(response.json()["results"]) == 1


def test_an_audit_event_cannot_be_created_through_the_api(admin_client, db, seeded):
    assert (
        admin_client.post(f"{BASE}/audit-events/", {}, format="json").status_code
        == 405
    )


def test_a_teacher_cannot_read_the_audit_log(teacher_client, db, seeded):
    assert teacher_client.get(f"{BASE}/audit-events/").status_code == 403


def test_the_audit_log_records_the_ip(admin_client, someone, db, seeded):
    admin_client.post(f"{BASE}/users/{someone.pk}/deactivate/")

    event = AuditEvent.objects.get()
    assert event.ip_address is not None
