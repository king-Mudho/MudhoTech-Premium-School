"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.library.services import library_service

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------------- books


def test_list_books_shows_derived_availability(librarian_client, atlas, member):
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    r = librarian_client.get(reverse("v1:library:book-list"))
    assert r.status_code == 200
    row = r.data["results"][0]
    assert row["total_copies"] == 2
    assert row["copies_on_loan"] == 1
    assert row["copies_available"] == 1


def test_a_book_with_copies_out_cannot_be_deleted(librarian_client, atlas, member):
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    r = librarian_client.delete(reverse("v1:library:book-detail", args=[atlas.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "book_on_loan"


def test_copy_count_cannot_be_set_below_outstanding_loans(librarian_client, atlas, member):
    library_service.issue_book(book=atlas, member=member)
    response = librarian_client.patch(reverse("v1:library:book-detail", args=[atlas.pk]), {"total_copies": 0}, format="json")
    assert response.status_code == 400
    atlas.refresh_from_db()
    assert atlas.total_copies == 2


def test_book_without_loans_is_soft_deleted_with_actor(librarian_client, atlas):
    from apps.library.models import Book

    response = librarian_client.delete(reverse("v1:library:book-detail", args=[atlas.pk]))
    assert response.status_code == 204
    removed = Book.all_objects.get(pk=atlas.pk)
    assert removed.deleted_at is not None
    assert removed.deleted_by_id is not None


def test_create_a_book(librarian_client, settings_14_days):
    r = librarian_client.post(
        reverse("v1:library:book-list"),
        {
            "accession_no": "LIB9999",
            "title": "New Title",
            "total_copies": 3,
            "unit_cost": "12.50",
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["copies_available"] == 3
    assert isinstance(r.data["unit_cost"], str), "API_CONVENTIONS §8"


# ----------------------------------------------------------------- members


def test_a_member_must_be_exactly_one_kind(librarian_client, learner, teacher):
    r = librarian_client.post(
        reverse("v1:library:member-list"),
        {"card_no": "LC5000", "joined_on": "2026-01-01"},
        format="json",
    )
    assert r.status_code == 400

    both = librarian_client.post(
        reverse("v1:library:member-list"),
        {
            "card_no": "LC5001",
            "learner": learner.pk,
            "staff": teacher.pk,
            "joined_on": "2026-01-01",
        },
        format="json",
    )
    assert both.status_code == 400


def test_member_history(librarian_client, atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 20))

    r = librarian_client.get(reverse("v1:library:member-history", args=[member.pk]))
    assert r.status_code == 200
    assert r.data["rows"][0]["days_overdue"] == 5
    assert r.data["total_fines"] == "2.5000"


def test_member_search_finds_staff_by_name_and_employee_number(librarian_client, staff_member):
    url = reverse("v1:library:member-list")
    for term in (staff_member.staff.user.first_name, staff_member.staff.employee_id):
        response = librarian_client.get(url, {"search": term})
        assert response.status_code == 200
        assert [row["id"] for row in response.data["results"]] == [staff_member.pk]


# -------------------------------------------------------------------- loans


def test_issue_a_book(librarian_client, atlas, member):
    r = librarian_client.post(
        reverse("v1:library:loan-list"),
        {"book": atlas.pk, "member": member.pk, "issued_on": "2026-03-01"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["due_on"] == "2026-03-15"
    assert r.data["returned_on"] is None


def test_issuing_beyond_the_copies_is_a_409(
    librarian_client, single_copy, member, staff_member
):
    library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    r = librarian_client.post(
        reverse("v1:library:loan-list"),
        {"book": single_copy.pk, "member": staff_member.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "no_copies_available"


def test_return_keeps_the_due_date(librarian_client, atlas, member):
    """★ The heart of it, over the API."""
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    r = librarian_client.post(
        reverse("v1:library:loan-return-book", args=[loan.pk]),
        {"returned_on": "2026-03-20"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["due_on"] == "2026-03-15"
    assert r.data["returned_on"] == "2026-03-20"
    assert r.data["days_overdue"] == 5
    assert r.data["fine"] == "2.5000"


def test_returning_twice_is_a_409(librarian_client, atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    librarian_client.post(
        reverse("v1:library:loan-return-book", args=[loan.pk]),
        {"returned_on": "2026-03-20"},
        format="json",
    )
    r = librarian_client.post(
        reverse("v1:library:loan-return-book", args=[loan.pk]),
        {"returned_on": "2026-03-21"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "already_returned"


def test_renew_a_loan(librarian_client, atlas, member):
    issued = date.today() + timedelta(days=1)
    loan = library_service.issue_book(book=atlas, member=member, issued_on=issued)
    r = librarian_client.post(reverse("v1:library:loan-renew", args=[loan.pk]))
    assert r.status_code == 200 and r.data["renewals"] == 1


def test_renewing_an_overdue_loan_is_a_409(librarian_client, atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2020, 3, 1)
    )
    r = librarian_client.post(reverse("v1:library:loan-renew", args=[loan.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "loan_overdue"


def test_loans_can_be_filtered_to_outstanding(librarian_client, atlas, single_copy, member):
    outstanding = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    closed = library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=closed, returned_on=date(2026, 3, 5))

    r = librarian_client.get(reverse("v1:library:loan-list"), {"outstanding": "true"})
    assert [row["id"] for row in r.data["results"]] == [outstanding.pk]


def test_loans_cannot_be_edited_directly(librarian_client, atlas, member):
    """Dates and fines are the service's business."""
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    r = librarian_client.patch(
        reverse("v1:library:loan-detail", args=[loan.pk]),
        {"due_on": "2099-01-01"},
        format="json",
    )
    assert r.status_code == 405


# ------------------------------------------------------------------ reports


def test_the_overdue_report(librarian_client, atlas, member):
    library_service.issue_book(book=atlas, member=member, issued_on=date(2020, 3, 1))
    r = librarian_client.get(reverse("v1:library:overdue"))
    assert r.status_code == 200
    assert len(r.data["rows"]) == 1
    assert isinstance(r.data["total_fine"], str)


def test_overdue_csv_export(librarian_client, atlas, member):
    library_service.issue_book(book=atlas, member=member, issued_on=date(2020, 3, 1))
    r = librarian_client.get(reverse("v1:library:overdue"), {"export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


def test_the_catalogue(librarian_client, atlas, single_copy, member):
    library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    r = librarian_client.get(reverse("v1:library:catalogue"))
    assert r.status_code == 200
    assert r.data["total_titles"] == 2
    assert r.data["total_available"] == 2  # 2 of atlas, 0 of the single copy


def test_the_catalogue_can_hide_unavailable(librarian_client, single_copy, member):
    library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    r = librarian_client.get(reverse("v1:library:catalogue"), {"available": "true"})
    assert all(row["accession_no"] != "LIB0002" for row in r.data["rows"])


def test_a_malformed_date_is_a_400(librarian_client, settings_14_days):
    r = librarian_client.get(reverse("v1:library:overdue"), {"as_of": "01-03-2026"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# ----------------------------------------------------------------- settings


def test_library_settings_can_be_read_and_changed(librarian_client, settings_14_days):
    r = librarian_client.get(reverse("v1:library:settings"))
    assert r.status_code == 200 and r.data["loan_period_days"] == 14

    updated = librarian_client.patch(
        reverse("v1:library:settings"), {"loan_period_days": 21}, format="json"
    )
    assert updated.status_code == 200 and updated.data["loan_period_days"] == 21


# --------------------------------------------------------------- permissions


def test_a_teacher_cannot_run_the_library(teacher_client, atlas, member):
    """
    Legacy's `Member::bookreturn()` had **no permission check at all** — any
    authenticated user could mark any loan returned — and `issue()` gated a
    write on `can_view`.
    """
    assert teacher_client.post(
        reverse("v1:library:loan-list"),
        {"book": atlas.pk, "member": member.pk},
        format="json",
    ).status_code == 403
    assert teacher_client.get(reverse("v1:library:overdue")).status_code == 403


def test_a_librarian_can_run_the_library(librarian_client, atlas, member):
    assert librarian_client.get(reverse("v1:library:book-list")).status_code == 200
    assert librarian_client.get(reverse("v1:library:catalogue")).status_code == 200
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    assert librarian_client.post(
        reverse("v1:library:loan-return-book", args=[loan.pk]), {}, format="json"
    ).status_code == 200
