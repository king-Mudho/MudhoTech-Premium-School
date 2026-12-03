import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import AuditAction, AuditEvent, Role, User
from apps.learners.models import Guardian, Learner, LearnerGuardian

pytestmark = pytest.mark.django_db
TEMP_PASSWORD = "Moonlight-Plant-57!"
NEW_PASSWORD = "BlueRiver-Forest-48!"


def test_guardian_login_creation_and_first_login(admin_client, learner):
    guardian = Guardian.objects.create(first_name="Sample", last_name="Parent")
    LearnerGuardian.objects.create(learner=learner, guardian=guardian)
    url = reverse("v1:learners:guardian-portal-login", kwargs={"pk": guardian.pk})
    response = admin_client.post(url, {"temporary_password": TEMP_PASSWORD}, format="json")
    assert response.status_code == 201
    assert response.data["username"] == f"G{guardian.pk}"
    assert TEMP_PASSWORD not in str(response.data)
    guardian.refresh_from_db()
    assert guardian.user.user_type == "guardian" and guardian.user.check_password(TEMP_PASSWORD)
    assert guardian.user.roles.filter(code="guardian").exists() and guardian.user.must_change_password
    assert AuditEvent.objects.filter(action=AuditAction.USER_CREATED, target=guardian.user).exists()
    assert admin_client.post(url, {"temporary_password": TEMP_PASSWORD}, format="json").status_code == 409

    client = APIClient(enforce_csrf_checks=True)
    client.get(reverse("v1:accounts:csrf"))
    csrf = client.cookies["csrftoken"].value
    signed_in = client.post(reverse("v1:accounts:login"), {"username": guardian.user.username, "password": TEMP_PASSWORD}, format="json", HTTP_X_CSRFTOKEN=csrf)
    assert signed_in.status_code == 200 and signed_in.data["must_change_password"]
    assert client.get(reverse("v1:core:personal-portal")).status_code == 403
    changed = client.post(reverse("v1:accounts:password-change"), {"current_password": TEMP_PASSWORD, "new_password": NEW_PASSWORD}, format="json", HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    assert changed.status_code == 204
    portal = client.get(reverse("v1:core:personal-portal"))
    assert portal.status_code == 200 and portal.data["learners"][0]["id"] == learner.id


def test_learner_login_and_password_validation(admin_client, learner):
    url = reverse("v1:learners:learner-portal-login", kwargs={"pk": learner.pk})
    assert admin_client.post(url, {"temporary_password": "123"}, format="json").status_code == 400
    learner.refresh_from_db()
    assert learner.user_id is None
    response = admin_client.post(url, {"temporary_password": TEMP_PASSWORD}, format="json")
    assert response.status_code == 201
    learner.refresh_from_db()
    assert learner.user.user_type == "learner" and learner.user.roles.filter(code="learner").exists()
    assert learner.user.check_password(TEMP_PASSWORD) and learner.user.must_change_password


def test_provision_requires_user_administration_approval(admin_client, learner, monkeypatch):
    user = User.objects.create_user(username="restricted_portal_admin", password=TEMP_PASSWORD)
    user.roles.add(Role.objects.get(code="admin"))
    original = user.has_module_action
    monkeypatch.setattr(user, "has_module_action", lambda module, action: False if module == "administration.user" and action == "approve" else original(module, action))
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("v1:learners:learner-portal-login", kwargs={"pk": learner.pk})
    assert client.post(url, {"temporary_password": TEMP_PASSWORD}, format="json").status_code == 403
    learner.refresh_from_db()
    assert learner.user_id is None


def test_inactive_person_cannot_receive_login(admin_client, guardian):
    guardian.is_active = False
    guardian.save(update_fields=["is_active"])
    response = admin_client.post(reverse("v1:learners:guardian-portal-login", kwargs={"pk": guardian.pk}), {"temporary_password": TEMP_PASSWORD}, format="json")
    assert response.status_code == 409
    guardian.refresh_from_db()
    assert guardian.user_id is None


def test_admin_password_reset_requires_next_sign_in_change(admin_client, learner):
    from apps.accounts.services import user_admin_service
    user = User.objects.create_user(username="reset_learner", password=TEMP_PASSWORD, user_type="learner")
    learner.user = user
    learner.save(update_fields=["user"])
    user_admin_service.reset_password(user=user, password=NEW_PASSWORD)
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD) and user.must_change_password


def test_implicit_login_creation_requires_approval(monkeypatch):
    user = User.objects.create_user(username="restricted_creator", password=TEMP_PASSWORD)
    user.roles.add(Role.objects.get(code="admin"))
    original = user.has_module_action
    monkeypatch.setattr(user, "has_module_action", lambda module, action: False if module == "administration.user" and action == "approve" else original(module, action))
    client = APIClient()
    client.force_authenticate(user=user)
    result = client.post(reverse("v1:learners:guardian-list"), {"first_name": "No", "last_name": "Account", "create_login": True}, format="json")
    assert result.status_code == 403
    assert not Guardian.objects.filter(first_name="No", last_name="Account").exists()


def test_linking_guardian_requires_guardian_permission(learner, guardian, monkeypatch):
    user = User.objects.create_user(username="restricted_linker", password=TEMP_PASSWORD)
    user.roles.add(Role.objects.get(code="admin"))
    original = user.has_module_action
    monkeypatch.setattr(user, "has_module_action", lambda module, action: False if module == "learners.guardian" and action == "add" else original(module, action))
    client = APIClient()
    client.force_authenticate(user=user)
    url = reverse("v1:learners:learner-add-guardian", kwargs={"pk": learner.pk})
    assert client.post(url, {"guardian": guardian.pk}, format="json").status_code == 403
    assert not LearnerGuardian.objects.filter(learner=learner, guardian=guardian).exists()
