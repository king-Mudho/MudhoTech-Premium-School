"""An authenticated fee-payment journey across staff roles."""
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User


@pytest.mark.django_db
def test_cashier_receives_payment_accountant_checks_it_teacher_is_denied(invoice, learner, seeded):
    def login(role):
        user = User.objects.create_user(username=f"billing_journey_{role}", password="LocalRoleTest123!")
        user.roles.add(Role.objects.get(code=role))
        client = APIClient()
        assert client.post(reverse("v1:accounts:login"), {"username": user.username, "password": "LocalRoleTest123!"}, format="json").status_code == 200
        return client

    cashier, accountant, teacher = login("cashier"), login("accountant"), login("teacher")
    result = cashier.post(reverse("v1:billing:payment-list"), {
        "learner": learner.pk, "amount": "100.00", "method": "cash",
        "allocations": [{"invoice": invoice.pk, "amount": "70.00"}],
    }, format="json")
    assert result.status_code == 201
    receipt_url = reverse("v1:billing:payment-receipt", args=[result.data["id"]])
    receipt = accountant.get(receipt_url)
    assert receipt.status_code == 200
    assert Decimal(receipt.data["allocated"]) == Decimal("70")
    assert Decimal(receipt.data["unallocated"]) == Decimal("30")
    assert teacher.get(receipt_url).status_code == 403
    invoice.refresh_from_db()
    assert invoice.balance == Decimal("280")
