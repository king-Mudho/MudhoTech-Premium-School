"""
The permission engine.

These tests encode the departures from MKS recorded in Blueprint §4:
* every module owns its codenames (no `class`-borrowing),
* all of a user's roles resolve (not just the first),
* superuser status is a flag, not a string comparison,
* a view that forgets to declare its module fails closed.
"""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import (
    PermissionGroup,
    PermissionModule,
    Role,
    RolePermission,
    User,
)


@pytest.fixture
def catalogue(db):
    """
    A small catalogue these engine tests control exactly.

    The real catalogue is seeded once per session (see the root conftest), and it
    already owns these codes. `update_or_create` therefore adopts the seeded rows
    and *forces* the attributes each test depends on — notably that
    `billing.invoice` supports approve and `billing.payment` does not. Plain
    `create` would collide, and plain `get_or_create` would silently inherit
    whatever the seed happens to say, making these tests depend on catalogue
    content they are not meant to be testing. Changes roll back with the test.
    """
    billing, _ = PermissionGroup.objects.update_or_create(
        code="billing", defaults={"name": "Billing", "is_active": True}
    )
    medical, _ = PermissionGroup.objects.update_or_create(
        code="medical", defaults={"name": "Medical", "is_active": True}
    )

    def module(group, code, name, *, supports_approve=False):
        obj, _ = PermissionModule.objects.update_or_create(
            code=code,
            defaults={
                "group": group,
                "name": name,
                "supports_approve": supports_approve,
                "is_active": True,
            },
        )
        return obj

    return {
        "invoice": module(billing, "billing.invoice", "Invoices", supports_approve=True),
        "payment": module(billing, "billing.payment", "Payments"),
        "record": module(medical, "medical.record", "Medical Records"),
    }


def _grant(role, module, **actions):
    return RolePermission.objects.create(role=role, module=module, **actions)


@pytest.mark.django_db
def test_permissions_resolve_from_role(catalogue):
    role = Role.objects.create(code="clerk", name="Clerk")
    _grant(role, catalogue["invoice"], can_view=True, can_add=True)
    user = User.objects.create_user(username="clerk1", password="x")
    user.roles.add(role)

    assert user.has_module_action("billing.invoice", "view")
    assert user.has_module_action("billing.invoice", "add")
    assert not user.has_module_action("billing.invoice", "delete")


@pytest.mark.django_db
def test_all_roles_resolve_not_just_the_first(catalogue):
    """
    MKS did `$record->roles = array($roles[0]->name => ...)` — only the first role
    was ever loaded, silently dropping the rest.
    """
    biller = Role.objects.create(code="biller", name="Biller")
    nurse = Role.objects.create(code="nurse", name="Nurse")
    _grant(biller, catalogue["invoice"], can_view=True)
    _grant(nurse, catalogue["record"], can_view=True)

    user = User.objects.create_user(username="multi", password="x")
    user.roles.add(biller, nurse)

    assert user.has_module_action("billing.invoice", "view")
    assert user.has_module_action("medical.record", "view")


@pytest.mark.django_db
def test_medical_is_not_reachable_via_an_unrelated_permission(catalogue):
    """
    Blueprint §4.3: in MKS, medical records were gated on the Academics `class`
    permission, so anyone who could view a class could read health data.
    """
    role = Role.objects.create(code="teacher_like", name="Teacher-like")
    _grant(role, catalogue["invoice"], can_view=True, can_add=True, can_change=True)
    user = User.objects.create_user(username="tchr", password="x")
    user.roles.add(role)

    assert not user.has_module_action("medical.record", "view")


@pytest.mark.django_db
def test_inactive_role_grants_nothing(catalogue):
    role = Role.objects.create(code="dormant", name="Dormant", is_active=False)
    _grant(role, catalogue["invoice"], can_view=True)
    user = User.objects.create_user(username="dormantuser", password="x")
    user.roles.add(role)

    assert not user.has_module_action("billing.invoice", "view")


@pytest.mark.django_db
def test_inactive_module_grants_nothing(catalogue):
    role = Role.objects.create(code="r", name="R")
    _grant(role, catalogue["invoice"], can_view=True)
    catalogue["invoice"].is_active = False
    catalogue["invoice"].save(update_fields=["is_active"])

    user = User.objects.create_user(username="u", password="x")
    user.roles.add(role)
    assert not user.has_module_action("billing.invoice", "view")


@pytest.mark.django_db
def test_superuser_role_is_a_flag_not_a_name(catalogue):
    """MKS compared the role name to the literal string 'Super Admin'."""
    impostor = Role.objects.create(code="super_admin_x", name="Super Admin")
    genuine = Role.objects.create(
        code="root", name="Root", is_superuser_role=True
    )

    faker = User.objects.create_user(username="faker", password="x")
    faker.roles.add(impostor)
    assert not faker.has_module_action("billing.invoice", "view")

    real = User.objects.create_user(username="real", password="x")
    real.roles.add(genuine)
    assert real.has_module_action("billing.invoice", "view")
    assert real.has_module_action("medical.record", "delete")


@pytest.mark.django_db
def test_unauthenticated_request_is_401_with_error_envelope():
    client = APIClient()
    response = client.get(reverse("v1:accounts:me"))
    assert response.status_code in (401, 403)
    assert response.data["error"]["code"] in ("not_authenticated", "permission_denied")


@pytest.mark.django_db
def test_denied_request_returns_403_json_not_a_redirect(db):
    """
    MKS answered a permission failure with `redirect('admin/unauthorized')` —
    HTTP 302 to an HTML page, indistinguishable from success to a fetch() client.
    """
    user = User.objects.create_user(username="nobody", password="x")
    client = APIClient()
    client.force_authenticate(user=user)

    response = client.get(reverse("v1:accounts:role-list"))
    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"


@pytest.mark.django_db
def test_view_without_declared_module_fails_closed(db, rf):
    from apps.core.permissions import HasModulePermission

    class ViewMissingModule:
        action = "list"

    request = rf.get("/")
    request.user = User.objects.create_user(username="x1", password="x")
    assert HasModulePermission().has_permission(request, ViewMissingModule()) is False


@pytest.mark.django_db
def test_seeded_roles_match_the_blueprint_matrix():
    """
    Blueprint §4.5 + owner decision OQ-1. In the legacy DB, Teacher, Accountant
    and Librarian hold ZERO permission rows and their dashboards do not exist.
    """
    from django.core.management import call_command

    call_command("seed_foundation", verbosity=0)

    teacher = Role.objects.get(code="teacher")
    accountant = Role.objects.get(code="accountant")
    librarian = Role.objects.get(code="librarian")
    cashier = Role.objects.get(code="cashier")

    for role in (teacher, accountant, librarian, cashier):
        assert role.permissions.exists(), f"{role.code} must have real permissions"

    def actions(role, code):
        rp = role.permissions.filter(module__code=code).first()
        return rp.granted_actions() if rp else set()

    # Teacher can record marks and attendance, but not touch billing.
    assert "change" in actions(teacher, "examinations.mark")
    assert actions(teacher, "billing.invoice") == set()

    # Accountant gets the finance access MKS accidentally denied it.
    assert "view" in actions(accountant, "finance.cashbook")
    assert "view" in actions(accountant, "billing.invoice")

    # Cashier can use the Cash Book — MKS locked them out of it entirely.
    assert "view" in actions(cashier, "finance.cashbook")
    # And their uniform grants actually work here.
    assert "add" in actions(cashier, "uniforms.pos")
    # But they cannot read medical records.
    assert actions(cashier, "medical.record") == set()

    # Librarian is scoped to the library.
    assert "delete" in actions(librarian, "library.book")
    assert actions(librarian, "finance.cashbook") == set()


@pytest.mark.django_db
def test_approve_only_granted_where_module_supports_it(catalogue):
    from django.core.management import call_command

    call_command("seed_foundation", verbosity=0)
    admin = Role.objects.get(code="admin")

    for rp in admin.permissions.select_related("module"):
        if rp.can_approve:
            assert rp.module.supports_approve, (
                f"{rp.module.code} granted approve but does not support it"
            )
