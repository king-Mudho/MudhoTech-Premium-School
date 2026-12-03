"""
Lending: issuing, returning, renewing, and the fines that follow.

BR-LIB-001  Due date and return date are separate fields.
BR-LIB-002  Availability is derived from copies less outstanding loans.
BR-LIB-003  A member cannot exceed their borrowing limit.
BR-LIB-004  A member is a learner or a staff member, exactly one.
BR-LIB-005  Overdue is computed from the due date, on return or at any time.
BR-LIB-006  A book with no free copy cannot be issued.
BR-LIB-007  The same member cannot hold two copies of one title.
BR-LIB-008  A returned loan is never re-returned.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.core.fields import ZERO
from apps.library.models import (
    Book,
    LibraryMember,
    LibrarySettings,
    Loan,
    MemberStatus,
)

QUANTUM = Decimal("0.0001")


class LibraryError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def copies_available(book: Book) -> int:
    """
    BR-LIB-002. Derived, never stored — legacy kept `available varchar(10)`
    beside `qty` with nothing keeping the two in step.
    """
    on_loan = Loan.objects.filter(book=book, returned_on__isnull=True).count()
    return book.total_copies - on_loan


@transaction.atomic
def issue_book(*, book, member, issued_on=None, due_on=None, user=None) -> Loan:
    """
    Lend a copy.

    Legacy took the due date from a form field and wrote it into the same column
    it would later use for the actual return date — see the module docstring.
    Here the loan period comes from the library's settings unless a librarian
    overrides it, and it lands in its own field.
    """
    settings = LibrarySettings.load()
    issued_on = issued_on or timezone.localdate()
    due_on = due_on or issued_on + timedelta(days=settings.loan_period_days)

    if due_on < issued_on:
        raise LibraryError("due_before_issue", "A book cannot fall due before it is lent.")
    # A member can borrow different titles concurrently, so locking only the
    # book would allow their borrowing limit to be exceeded.
    member = LibraryMember.objects.select_for_update().get(pk=member.pk)
    locked = Book.objects.select_for_update().filter(pk=book.pk).first()
    if locked is None or not locked.is_active:
        raise LibraryError("book_inactive", "This book is no longer in circulation.")
    if member.status != MemberStatus.ACTIVE:
        raise LibraryError(
            "member_not_active",
            f"{member.name}'s membership is {member.get_status_display().lower()}.",
        )

    # BR-LIB-006. Lock the book so two librarians cannot both lend the last copy.
    if copies_available(locked) <= 0:
        raise LibraryError(
            "no_copies_available",
            f"All {locked.total_copies} copies of {locked.title} are out.",
        )

    # BR-LIB-003
    outstanding = Loan.objects.filter(member=member, returned_on__isnull=True).count()
    if outstanding >= member.borrowing_limit:
        raise LibraryError(
            "borrowing_limit_reached",
            f"{member.name} already has {outstanding} books out, and the limit "
            f"is {member.borrowing_limit}.",
        )

    # BR-LIB-007 — a second copy of the same title is almost always a mistake,
    # and it makes "has this member returned it?" ambiguous.
    if Loan.objects.filter(
        member=member, book=book, returned_on__isnull=True
    ).exists():
        raise LibraryError(
            "already_holding_title",
            f"{member.name} already has a copy of {book.title}.",
        )

    return Loan.objects.create(
        book=locked,
        member=member,
        issued_on=issued_on,
        due_on=due_on,
        issued_by=user,
        created_by=user,
        updated_by=user,
    )


def fine_for(loan: Loan, *, as_of=None) -> Decimal:
    """
    What a loan owes, from the days it is (or was) overdue.

    BR-LIB-005. Legacy had no fine fields at all — which follows from having
    destroyed the due date on return, since overdue could not be computed.
    """
    settings = LibrarySettings.load()
    if settings.fine_per_day <= ZERO:
        return ZERO

    days = loan.days_overdue(as_of=as_of)
    if days <= 0:
        return ZERO

    fine = _q(settings.fine_per_day * days)
    if settings.max_fine_per_loan is not None:
        # A ceiling, so a book forgotten for a year does not produce a bill
        # nobody will ever pay and everybody will argue about.
        fine = min(fine, _q(settings.max_fine_per_loan))
    return fine


@transaction.atomic
def return_book(*, loan, returned_on=None, waive_fine=False, note="", user=None) -> Loan:
    """
    Take a book back, and work out what it owes.

    ★ `returned_on` is written to its **own** field. `due_on` is untouched, so
    "was this late, and by how much?" stays answerable forever.
    """
    loan = Loan.objects.select_for_update().get(pk=loan.pk)
    if loan.returned_on is not None:
        # BR-LIB-008
        raise LibraryError(
            "already_returned",
            f"That copy came back on {loan.returned_on}.",
        )

    returned_on = returned_on or timezone.localdate()
    if returned_on < loan.issued_on:
        raise LibraryError(
            "returned_before_issue", "A book cannot come back before it went out."
        )

    loan.returned_on = returned_on
    loan.fine = ZERO if waive_fine else fine_for(loan)
    loan.fine_waived = waive_fine
    loan.received_by = user
    loan.note = note or loan.note
    loan.updated_by = user
    loan.save(
        update_fields=[
            "returned_on", "fine", "fine_waived", "received_by", "note",
            "updated_by", "updated_at",
        ]
    )
    return loan


@transaction.atomic
def renew_loan(*, loan, user=None) -> Loan:
    """
    Extend a loan by another period.

    Refused once it is overdue: renewing a late book would quietly erase the
    lateness, which is the same class of mistake as overwriting the due date.
    """
    loan = Loan.objects.select_for_update().get(pk=loan.pk)
    settings = LibrarySettings.load()

    if loan.returned_on is not None:
        raise LibraryError("already_returned", "That loan is closed.")
    if loan.renewals >= settings.renewals_allowed:
        raise LibraryError(
            "renewal_limit_reached",
            f"That loan has already been renewed {loan.renewals} time(s).",
        )
    if loan.days_overdue() > 0:
        raise LibraryError(
            "loan_overdue",
            f"That book is {loan.days_overdue()} days overdue. Return it before "
            "renewing.",
        )

    loan.due_on = loan.due_on + timedelta(days=settings.loan_period_days)
    loan.renewals += 1
    loan.updated_by = user
    loan.save(update_fields=["due_on", "renewals", "updated_by", "updated_at"])
    return loan


@transaction.atomic
def mark_lost(*, loan, user=None) -> Loan:
    """
    Write a copy off, charging the borrower what it cost.

    The loan closes — otherwise the copy would count as out forever and the
    title's availability would be permanently understated.
    """
    loan = Loan.objects.select_for_update().get(pk=loan.pk)
    if loan.returned_on is not None:
        raise LibraryError("already_returned", "That loan is closed.")

    book = Book.objects.select_for_update().get(pk=loan.book_id)
    if book.total_copies < 1:
        raise LibraryError("invalid_stock", "The recorded copy count must be reconciled before writing off this loss.")
    book.total_copies -= 1
    book.updated_by = user
    book.save(update_fields=["total_copies", "updated_by", "updated_at"])

    loan.is_lost = True
    loan.returned_on = timezone.localdate()
    loan.fine = _q(book.unit_cost)
    loan.received_by = user
    loan.updated_by = user
    loan.save(
        update_fields=[
            "is_lost", "returned_on", "fine", "received_by", "updated_by", "updated_at"
        ]
    )
    return loan


# ------------------------------------------------------------------- reports


def overdue_report(*, as_of=None):
    """
    Everything out past its due date, with what it owes so far.

    Legacy could not produce this at all for returned books, and for outstanding
    ones only by reading `return_date` — which meant the due date only until the
    book came back.
    """
    as_of = as_of or timezone.localdate()
    loans = (
        Loan.objects.filter(returned_on__isnull=True, due_on__lt=as_of)
        .select_related("book", "member__learner", "member__staff")
        .order_by("due_on")
    )

    rows = []
    total_fine = ZERO
    for loan in loans:
        fine = fine_for(loan, as_of=as_of)
        rows.append(
            {
                "loan": loan.pk,
                "book": loan.book.title,
                "accession_no": loan.book.accession_no,
                "member": loan.member.name,
                "card_no": loan.member.card_no,
                "kind": loan.member.kind,
                "issued_on": loan.issued_on,
                "due_on": loan.due_on,
                "days_overdue": loan.days_overdue(as_of=as_of),
                "fine": fine,
            }
        )
        total_fine += fine

    return {"as_of": as_of, "rows": rows, "total_fine": total_fine}


def catalogue_report(*, subject=None, only_available=False):
    """The catalogue with live availability."""
    books = Book.objects.filter(is_active=True).select_related("subject")
    if subject is not None:
        books = books.filter(subject=subject)

    books = books.annotate(
        on_loan=Count("loans", filter=Q(loans__returned_on__isnull=True))
    ).order_by("title")

    rows = []
    for book in books:
        available = book.total_copies - book.on_loan
        if only_available and available <= 0:
            continue
        rows.append(
            {
                "book": book.pk,
                "accession_no": book.accession_no,
                "title": book.title,
                "author": book.author,
                "subject": book.subject.name if book.subject_id else None,
                "rack": book.rack,
                "total_copies": book.total_copies,
                "on_loan": book.on_loan,
                "available": available,
            }
        )

    return {
        "rows": rows,
        "total_titles": len(rows),
        "total_copies": sum(row["total_copies"] for row in rows),
        "total_available": sum(row["available"] for row in rows),
    }


def member_history(*, member):
    """
    Every loan a member has ever had, with how late each one was.

    The question legacy destroyed the data to answer.
    """
    loans = (
        Loan.objects.filter(member=member)
        .select_related("book")
        .order_by("-issued_on")
    )
    rows = [
        {
            "loan": loan.pk,
            "book": loan.book.title,
            "accession_no": loan.book.accession_no,
            "issued_on": loan.issued_on,
            "due_on": loan.due_on,
            "returned_on": loan.returned_on,
            "days_overdue": loan.days_overdue(),
            "fine": loan.fine,
            "fine_waived": loan.fine_waived,
            "is_lost": loan.is_lost,
            "outstanding": loan.is_outstanding,
        }
        for loan in loans
    ]
    return {
        "member": {
            "id": member.pk,
            "card_no": member.card_no,
            "name": member.name,
            "kind": member.kind,
            "borrowing_limit": member.borrowing_limit,
        },
        "rows": rows,
        "on_loan": sum(1 for row in rows if row["outstanding"]),
        "total_fines": sum((row["fine"] for row in rows), ZERO),
    }
