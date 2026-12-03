"""Login-to-logout smoke journeys for the seeded school roles."""
import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role,allowed",
    [
        ("admin", {"billing", "library", "payroll"}),
        ("teacher", set()),
        ("cashier", {"billing"}),
        ("accountant", {"billing", "payroll"}),
        ("librarian", {"library"}),
        ("school_nurse", {"medical"}),
        ("hr_officer", {"payroll"}),
        ("learner", set()),
        ("guardian", set()),
    ],
)
def test_role_sign_in_scope_and_logout(role, allowed, seeded):
    user = User.objects.create_user(
        username=f"journey_{role}", password="LocalRoleTest123!",
        user_type=role if role in {"learner", "guardian"} else "staff",
    )
    user.roles.add(Role.objects.get(code=role))
    client = APIClient()
    login = client.post("/api/v1/auth/login/", {"username": user.username, "password": "LocalRoleTest123!"}, format="json")
    assert login.status_code == 200
    assert client.get("/api/v1/settings/current-context/").status_code == 200
    endpoints = {
        "billing": "/api/v1/billing/invoices/",
        "library": "/api/v1/library/books/",
        "medical": "/api/v1/medical/records/",
        "payroll": "/api/v1/payroll/runs/",
    }
    for module, endpoint in endpoints.items():
        response = client.get(endpoint)
        assert response.status_code == (200 if module in allowed else 403), (role, module, response.status_code)
    assert client.post("/api/v1/auth/logout/").status_code in (200, 204)
    assert client.get("/api/v1/settings/current-context/").status_code in (401, 403)
