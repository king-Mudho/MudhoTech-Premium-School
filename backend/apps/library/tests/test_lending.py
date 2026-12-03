"""
Lending.

The first test is the one that matters: legacy destroyed the due date when a
book came back.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.library.models import LibraryMember, Loan, MemberStatus
from apps.library.services import library_service
from apps.library.services.library_service import LibraryError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------ ★ the due date


def test_returning_a_book_does_not_destroy_the_due_date(atlas, member):
    """
    ★ **The defect this module exists to fix.**

    `Member::issue()` wrote the **due date** into `book_issues.return_date`;
    `Member::bookreturn()` then overwrote the same column with the **actual
    return date**. The moment a book came back, the date it had been due was
    gone — so nothing could say whether it was late, by how much, or how often a
    borrower is late. There were no fine fields anywhere, which follows.
    """
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    assert loan.due_on == date(2026, 3, 15)

    library_service.return_book(loan=loan, returned_on=date(2026, 3, 20))
    loan.refresh_from_db()

    # Both dates survive, so the question stays answerable forever.
    assert loan.due_on == date(2026, 3, 15)
    assert loan.returned_on == date(2026, 3, 20)
    assert loan.days_overdue() == 5


def test_a_fine_is_charged_on_the_days_actually_overdue(atlas, member):
    """5 days at 50c."""
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 20))
    loan.refresh_from_db()
    assert loan.fine == Decimal("2.5000")


def test_an_on_time_return_owes_nothing(atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 14))
    loan.refresh_from_db()
    assert loan.days_overdue() == 0
    assert loan.fine == Decimal("0.0000")


def test_a_fine_is_capped(atlas, member, settings_14_days):
    """
    A book forgotten for a year should not produce a bill nobody will pay and
    everybody will argue about.
    """
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 1, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 12, 31))
    loan.refresh_from_db()
    assert loan.fine == Decimal("20.0000")


def test_a_fine_can_be_waived(atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(
        loan=loan, returned_on=date(2026, 3, 20), waive_fine=True
    )
    loan.refresh_from_db()
    assert loan.fine == Decimal("0.0000") and loan.fine_waived is True
    # The lateness is still on the record even though nothing is charged.
    assert loan.days_overdue() == 5


def test_no_fine_rate_means_no_fines(atlas, member, settings_14_days):
    settings_14_days.fine_per_day = Decimal("0")
    settings_14_days.save()

    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 4, 30))
    loan.refresh_from_db()
    assert loan.fine == Decimal("0.0000")


# ---------------------------------------------------------------- issuing


def test_availability_is_derived_from_loans(atlas, member, staff_member):
    """
    BR-LIB-002. Legacy stored `available varchar(10)` beside `qty` with nothing
    keeping the two in step.
    """
    assert library_service.copies_available(atlas) == 2

    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    assert library_service.copies_available(atlas) == 1

    library_service.issue_book(
        book=atlas, member=staff_member, issued_on=date(2026, 3, 1)
    )
    assert library_service.copies_available(atlas) == 0


def test_the_last_copy_cannot_be_lent_twice(single_copy, member, staff_member):
    """BR-LIB-006."""
    library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(
            book=single_copy, member=staff_member, issued_on=date(2026, 3, 1)
        )
    assert exc.value.code == "no_copies_available"


def test_returning_frees_a_copy(single_copy, member, staff_member):
    loan = library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 10))

    again = library_service.issue_book(
        book=single_copy, member=staff_member, issued_on=date(2026, 3, 11)
    )
    assert again.pk is not None


def test_the_borrowing_limit_is_enforced(atlas, single_copy, member, settings_14_days):
    """BR-LIB-003. Legacy had no limit at all."""
    from apps.library.models import Book

    third = Book.objects.create(accession_no="LIB0003", title="Third", total_copies=1)
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    library_service.issue_book(book=single_copy, member=member, issued_on=date(2026, 3, 1))

    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(book=third, member=member, issued_on=date(2026, 3, 1))
    assert exc.value.code == "borrowing_limit_reached"


def test_a_member_cannot_hold_two_copies_of_one_title(atlas, member):
    """BR-LIB-007 — it makes "have they returned it?" ambiguous."""
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 2))
    assert exc.value.code == "already_holding_title"


def test_a_suspended_member_cannot_borrow(atlas, member):
    member.status = MemberStatus.SUSPENDED
    member.save()
    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    assert exc.value.code == "member_not_active"


def test_an_inactive_book_cannot_be_lent(atlas, member):
    atlas.is_active = False
    atlas.save()
    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    assert exc.value.code == "book_inactive"


# ---------------------------------------------------------------- returning


def test_a_loan_cannot_be_returned_twice(atlas, member):
    """
    BR-LIB-008. Legacy had `is_returned int(11)` as a separate flag from the
    date, so the two could disagree.
    """
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 10))
    with pytest.raises(LibraryError) as exc:
        library_service.return_book(loan=loan, returned_on=date(2026, 3, 11))
    assert exc.value.code == "already_returned"


def test_a_book_cannot_come_back_before_it_went_out(atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    with pytest.raises(LibraryError) as exc:
        library_service.return_book(loan=loan, returned_on=date(2026, 2, 1))
    assert exc.value.code == "returned_before_issue"


def test_outstanding_is_defined_by_the_return_date(atlas, member):
    """No `is_returned` flag exists to fall out of step with the date."""
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    assert loan.is_outstanding

    library_service.return_book(loan=loan, returned_on=date(2026, 3, 10))
    loan.refresh_from_db()
    assert not loan.is_outstanding

    field_names = {f.name for f in Loan._meta.get_fields()}
    assert "is_returned" not in field_names


# ------------------------------------------------------------------ renewal


def test_a_loan_can_be_renewed(atlas, member):
    """Dated forward: a loan already past its due date cannot be renewed."""
    issued = date.today() + timedelta(days=1)
    loan = library_service.issue_book(book=atlas, member=member, issued_on=issued)
    original_due = loan.due_on

    library_service.renew_loan(loan=loan)
    loan.refresh_from_db()
    assert loan.due_on == original_due + timedelta(days=14)
    assert loan.renewals == 1


def test_renewal_is_limited(atlas, member):
    issued = date.today() + timedelta(days=1)
    loan = library_service.issue_book(book=atlas, member=member, issued_on=issued)
    library_service.renew_loan(loan=loan)
    with pytest.raises(LibraryError) as exc:
        library_service.renew_loan(loan=loan)
    assert exc.value.code == "renewal_limit_reached"


def test_an_overdue_loan_cannot_be_renewed(atlas, member):
    """
    Renewing a late book would quietly erase the lateness — the same class of
    mistake as overwriting the due date.
    """
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2020, 3, 1)
    )
    with pytest.raises(LibraryError) as exc:
        library_service.renew_loan(loan=loan)
    assert exc.value.code == "loan_overdue"


# --------------------------------------------------------------------- lost


def test_a_lost_book_is_charged_at_cost_and_closes_the_loan(atlas, member):
    """
    Otherwise the copy counts as out forever and the title's availability is
    permanently understated.
    """
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.mark_lost(loan=loan)
    loan.refresh_from_db()

    assert loan.is_lost and loan.returned_on is not None
    assert loan.fine == Decimal("35.0000")
    atlas.refresh_from_db()
    assert atlas.total_copies == 1
    assert library_service.copies_available(atlas) == 1


def test_losing_the_last_copy_leaves_none_available(single_copy, member):
    loan = library_service.issue_book(book=single_copy, member=member)
    library_service.mark_lost(loan=loan)
    single_copy.refresh_from_db()
    assert single_copy.total_copies == 0
    assert library_service.copies_available(single_copy) == 0
    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(book=single_copy, member=member)
    assert exc.value.code == "no_copies_available"


# ---------------------------------------------------------------- membership


def test_a_member_is_a_learner_or_a_staff_member_exactly_one(learner, teacher):
    """
    BR-LIB-004. Legacy's `libarary_members` held `member_type varchar(50)` plus
    `member_id int(11)` — a polymorphic key into two tables that no foreign key
    could protect.
    """
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        LibraryMember.objects.create(
            card_no="LC9998", joined_on=date(2026, 1, 1)
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        LibraryMember.objects.create(
            card_no="LC9999", learner=learner, staff=teacher, joined_on=date(2026, 1, 1)
        )


def test_a_member_knows_which_kind_it_is(member, staff_member):
    assert member.kind == "learner"
    assert staff_member.kind == "staff"
    assert member.name == "Tanaka Chikwati"


# ------------------------------------------------------------------ reports


def test_the_overdue_report(atlas, single_copy, member, staff_member):
    library_service.issue_book(book=atlas, member=member, issued_on=date(2020, 3, 1))
    library_service.issue_book(
        book=single_copy, member=staff_member, issued_on=date(2099, 3, 1)
    )

    report = library_service.overdue_report()
    assert len(report["rows"]) == 1
    assert report["rows"][0]["book"] == "Atlas of Zimbabwe"
    assert report["total_fine"] > Decimal("0")


def test_the_catalogue_shows_live_availability(atlas, member):
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    report = library_service.catalogue_report()
    row = next(r for r in report["rows"] if r["accession_no"] == "LIB0001")
    assert row["total_copies"] == 2 and row["on_loan"] == 1 and row["available"] == 1


def test_the_catalogue_can_hide_what_is_all_out(single_copy, member):
    library_service.issue_book(
        book=single_copy, member=member, issued_on=date(2026, 3, 1)
    )
    report = library_service.catalogue_report(only_available=True)
    assert all(row["accession_no"] != "LIB0002" for row in report["rows"])


def test_member_history_shows_how_late_each_loan_was(atlas, member):
    """The question legacy destroyed the data to answer."""
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 20))

    history = library_service.member_history(member=member)
    assert history["rows"][0]["days_overdue"] == 5
    assert history["total_fines"] == Decimal("2.5000")
    assert history["on_loan"] == 0
