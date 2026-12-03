"""Receipt references must remain intact when administering accounts."""
from decimal import Decimal

import pytest
from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse

from apps.accounts.admin import UserAdmin
from apps.accounts.models import User
from apps.billing.models import Payment
from apps.billing.services.payment_service import receive_payment


@pytest.mark.django_db
def test_admin_protects_receipt_users_and_explains_deactivation(client, learner):
    operator = User.objects.create_superuser(username="receipt-admin", password="synthetic-password")
    creator = User.objects.create_user(username="receipt-creator")
    receiver = User.objects.create_user(username="receipt-receiver")
    deleter = User.objects.create_user(username="receipt-deleter")
    unrelated = User.objects.create_user(username="unrelated-account")
    payment = receive_payment(learner=learner, amount=Decimal("10"), user=creator, received_by=receiver)
    payment.delete(deleted_by=deleter)

    request = RequestFactory().get("/admin/accounts/user/")
    request.user = operator
    user_admin = UserAdmin(User, admin.site)
    for user in (creator, receiver, deleter):
        assert not user_admin.has_delete_permission(request, user)
        assert "Deactivate" in user_admin.receipt_history_notice(user)
    assert user_admin.has_delete_permission(request, unrelated)
    assert "delete_selected" not in user_admin.get_actions(request)

    client.force_login(operator)
    change = client.get(reverse("admin:accounts_user_change", args=[creator.pk]))
    assert change.status_code == 200
    assert b"Deactivate it instead of deleting it" in change.content
    deletion = client.post(reverse("admin:accounts_user_delete", args=[creator.pk]), {"post": "yes"})
    assert deletion.status_code == 403
    assert User.objects.filter(pk=creator.pk).exists()
    assert Payment.all_objects.filter(pk=payment.pk, created_by=creator).exists()
