"""A complete, authenticated lending journey across staff roles."""
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User


@pytest.mark.django_db
def test_librarian_lending_is_visible_to_admin_and_denied_to_teacher(learner, settings_14_days, seeded):
    def login(role):
        user = User.objects.create_user(username=f"journey_{role}", password="LocalRoleTest123!")
        user.roles.add(Role.objects.get(code=role))
        client = APIClient()
        response = client.post(reverse("v1:accounts:login"), {"username": user.username, "password": "LocalRoleTest123!"}, format="json")
        assert response.status_code == 200
        return client

    librarian, administrator, teacher = login("librarian"), login("admin"), login("teacher")
    book = librarian.post(reverse("v1:library:book-list"), {"accession_no": "TEST-LIB-1", "title": "Test book", "total_copies": 1, "unit_cost": "10.00"}, format="json")
    assert book.status_code == 201
    member = librarian.post(reverse("v1:library:member-list"), {"card_no": "TEST-CARD-1", "learner": learner.pk, "joined_on": "2026-01-01"}, format="json")
    assert member.status_code == 201
    loan = librarian.post(reverse("v1:library:loan-list"), {"book": book.data["id"], "member": member.data["id"], "issued_on": "2026-03-01"}, format="json")
    assert loan.status_code == 201
    loan_url = reverse("v1:library:loan-detail", args=[loan.data["id"]])
    assert administrator.get(loan_url).data["returned_on"] is None
    assert teacher.get(loan_url).status_code == 403
    returned = librarian.post(reverse("v1:library:loan-return-book", args=[loan.data["id"]]), {"returned_on": "2026-03-10"}, format="json")
    assert returned.status_code == 200
    assert administrator.get(loan_url).data["returned_on"] == "2026-03-10"
    assert librarian.get(reverse("v1:library:book-detail", args=[book.data["id"]])).data["copies_available"] == 1
