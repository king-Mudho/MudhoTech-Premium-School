"""Staff API: endpoints, permissions per role, pagination."""

import pytest
from django.urls import reverse

from apps.staff.models import StaffProfile
from apps.staff.services import staff_service


@pytest.mark.django_db
def test_onboard_a_staff_member(admin_client, department, designation):
    response = admin_client.post(
        reverse("v1:staff:staff-list"),
        {
            "first_name": "Rutendo",
            "last_name": "Sibanda",
            "email": "r.sibanda@example.com",
            "department": department.id,
            "designation": designation.id,
            "role_codes": ["teacher"],
        },
        format="json",
    )
    assert response.status_code == 201
    assert response.data["employee_id"].startswith("EMP")
    assert response.data["username"]
    assert [r["code"] for r in response.data["roles"]] == ["teacher"]


@pytest.mark.django_db
def test_duplicate_employee_id_returns_409(admin_client, staff):
    response = admin_client.post(
        reverse("v1:staff:staff-list"),
        {
            "first_name": "Dup",
            "last_name": "Licate",
            "employee_id": staff.employee_id,
        },
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "employee_id_taken"


@pytest.mark.django_db
def test_duplicate_email_returns_409(admin_client, staff):
    response = admin_client.post(
        reverse("v1:staff:staff-list"),
        {"first_name": "X", "last_name": "Y", "email": staff.user.email},
        format="json",
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "email_taken"


@pytest.mark.django_db
def test_staff_list_is_paginated_and_searchable(admin_client, staff):
    response = admin_client.get(reverse("v1:staff:staff-list"))
    assert response.status_code == 200
    for key in ("count", "page", "page_size", "total_pages", "results"):
        assert key in response.data

    hit = admin_client.get(reverse("v1:staff:staff-list"), {"search": "Tendai"})
    assert hit.data["count"] == 1
    assert hit.data["results"][0]["role_names"] == ["Teacher"]


@pytest.mark.django_db
def test_staff_can_be_filtered_by_department(admin_client, staff, department):
    response = admin_client.get(
        reverse("v1:staff:staff-list"), {"department": department.id}
    )
    assert response.data["count"] == 1


@pytest.mark.django_db
def test_set_roles_endpoint(admin_client, staff):
    """BR-STF-004 through the API."""
    response = admin_client.post(
        reverse("v1:staff:staff-set-roles", args=[staff.id]),
        {"role_codes": ["teacher", "librarian"]},
        format="json",
    )
    assert response.status_code == 200
    assert {r["code"] for r in response.data["roles"]} == {"teacher", "librarian"}


@pytest.mark.django_db
def test_set_roles_rejects_unknown_role(admin_client, staff):
    response = admin_client.post(
        reverse("v1:staff:staff-set-roles", args=[staff.id]),
        {"role_codes": ["sorcerer"]},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["error"]["code"] == "unknown_role"


@pytest.mark.django_db
def test_deactivate_and_reactivate(admin_client, staff):
    url = reverse("v1:staff:staff-set-active", args=[staff.id])

    off = admin_client.post(url, {"is_active": False}, format="json")
    assert off.status_code == 200
    assert off.data["is_active"] is False
    assert off.data["left_on"] is not None

    on = admin_client.post(url, {"is_active": True}, format="json")
    assert on.data["is_active"] is True
    assert on.data["left_on"] is None


@pytest.mark.django_db
def test_delete_is_a_soft_delete(admin_client, staff):
    response = admin_client.delete(reverse("v1:staff:staff-detail", args=[staff.id]))
    assert response.status_code == 204
    assert not StaffProfile.objects.filter(pk=staff.id).exists()
    assert StaffProfile.all_objects.filter(pk=staff.id).exists()


@pytest.mark.django_db
def test_department_in_use_returns_409(admin_client, staff, department):
    response = admin_client.delete(
        reverse("v1:staff:department-detail", args=[department.id])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "department_in_use"


@pytest.mark.django_db
def test_designation_in_use_returns_409(admin_client, staff, designation):
    response = admin_client.delete(
        reverse("v1:staff:designation-detail", args=[designation.id])
    )
    assert response.status_code == 409
    assert response.data["error"]["code"] == "designation_in_use"


@pytest.mark.django_db
def test_summary_endpoint(admin_client, staff):
    response = admin_client.get(reverse("v1:staff:summary"))
    assert response.status_code == 200
    assert response.data["total"] == 1
    assert response.data["active"] == 1
    assert response.data["departments"] == 1


# ---------------------------------------------------------------- permissions


@pytest.mark.django_db
def test_hr_officer_can_manage_staff(hr_client, department):
    """HR owns this module."""
    response = hr_client.post(
        reverse("v1:staff:staff-list"),
        {"first_name": "New", "last_name": "Hire", "department": department.id},
        format="json",
    )
    assert response.status_code == 201


@pytest.mark.django_db
def test_teacher_cannot_create_staff(teacher_client):
    response = teacher_client.post(
        reverse("v1:staff:staff-list"),
        {"first_name": "No", "last_name": "Way"},
        format="json",
    )
    assert response.status_code == 403
    assert response.data["error"]["code"] == "permission_denied"


@pytest.mark.django_db
def test_librarian_can_read_staff(db, seeded, staff):
    """The librarian needs to look up staff borrowing books."""
    from rest_framework.test import APIClient

    from apps.accounts.models import Role, User

    user = User.objects.create_user(username="lib", password="x")
    user.roles.add(Role.objects.get(code="librarian"))
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:staff:staff-list")).status_code == 200


@pytest.mark.django_db
def test_anonymous_access_is_refused():
    from rest_framework.test import APIClient

    response = APIClient().get(reverse("v1:staff:staff-list"))
    assert response.status_code in (401, 403)
    assert "error" in response.data


# --------------------------------------------------- audit 2026-12-07 (D-039..D-042)


@pytest.mark.django_db
def test_hr_cannot_hand_out_roles(hr_client, admin_client, staff):
    """
    D-039, BR-STF-007. Roles decide who can do what, so granting them belongs
    to account administration (`administration.user`) and is audited. HR held
    only `staff.*`, yet could make anyone, themselves included, a Super Admin.
    """
    from apps.accounts.models import AuditAction, AuditEvent
    from apps.staff.models import StaffProfile

    url = reverse("v1:staff:staff-set-roles", args=[staff.id])
    assert hr_client.post(url, {"role_codes": ["super_admin"]}, format="json").status_code == 403

    before = StaffProfile.objects.count()
    onboard = hr_client.post(
        reverse("v1:staff:staff-list"),
        {"first_name": "New", "last_name": "Boss", "role_codes": ["super_admin"]},
        format="json",
    )
    assert onboard.status_code == 403
    assert onboard.data["error"]["code"] == "roles_need_account_admin"
    assert StaffProfile.objects.count() == before

    granted = admin_client.post(url, {"role_codes": ["teacher", "librarian"]}, format="json")
    assert granted.status_code == 200
    assert AuditEvent.objects.filter(
        action=AuditAction.ROLES_CHANGED, target=staff.user
    ).exists()


@pytest.mark.django_db
def test_deleting_a_staff_member_closes_their_login(admin_client, staff):
    """D-040, BR-STF-006. A removed staff record no longer signs in."""
    response = admin_client.delete(reverse("v1:staff:staff-detail", args=[staff.id]))
    assert response.status_code == 204
    staff.user.refresh_from_db()
    assert staff.user.is_active is False


@pytest.mark.django_db
def test_an_edit_cannot_switch_a_staff_member_off(admin_client, staff):
    """
    D-041, BR-STF-006. Editing `is_active` marked a profile as left while the
    login kept working; only set-active changes it.
    """
    response = admin_client.patch(
        reverse("v1:staff:staff-detail", args=[staff.id]), {"is_active": False}, format="json"
    )
    assert response.status_code == 200
    staff.refresh_from_db()
    staff.user.refresh_from_db()
    assert staff.is_active is True
    assert staff.user.is_active is True


@pytest.mark.django_db
def test_set_active_reads_its_input_and_is_audited(admin_client, staff, seeded):
    """
    D-042, BR-STF-006. "false" was read as true (any non-empty string is), a
    malformed leaving date failed with a server error, and nobody could tell
    later who had switched a login off.
    """
    from rest_framework.test import APIClient

    from apps.accounts.models import AuditAction, AuditEvent, Role

    url = reverse("v1:staff:staff-set-active", args=[staff.id])
    assert admin_client.post(url, {"is_active": "false", "left_on": "31/12/2026"}, format="json").status_code == 400

    off = admin_client.post(url, {"is_active": "false"}, format="json")
    assert off.status_code == 200
    staff.user.refresh_from_db()
    assert staff.user.is_active is False
    assert AuditEvent.objects.filter(
        action=AuditAction.USER_DEACTIVATED, target=staff.user
    ).exists()

    # Nobody switches off their own login.
    me = staff_service.onboard_staff(first_name="Ad", last_name="Min", role_codes=["admin"])
    client = APIClient()
    client.force_authenticate(user=me.user)
    mine = client.post(
        reverse("v1:staff:staff-set-active", args=[me.id]), {"is_active": False}, format="json"
    )
    assert mine.status_code == 409
    assert mine.data["error"]["code"] == "cannot_deactivate_yourself"
