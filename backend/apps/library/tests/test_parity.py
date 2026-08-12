"""
Functional parity — Library.

The defining defect is subtle and destructive: `book_issues.return_date` meant
the due date until the book came back, and the actual return date afterwards.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.library.models import Book, LibraryMember, Loan
from apps.library.services import library_service

pytestmark = pytest.mark.django_db


# ------------------------------------------------------- ★ the two dates


def test_parity_due_date_and_return_date_are_separate_fields():
    """
    ★ **Deprecate** MKS.

    `Member::issue()` wrote the **due date** into `book_issues.return_date`.
    `Member::bookreturn()` then wrote the **actual return date** into the same
    column:

        $data = array('id' => $id, 'return_date' => $date, 'is_returned' => 1);

    One column, two meanings, and the first destroyed by the second. Once a book
    was back, nothing could say whether it had been late.
    """
    field_names = {f.name for f in Loan._meta.get_fields()}
    assert "due_on" in field_names
    assert "returned_on" in field_names
    assert "return_date" not in field_names


def test_parity_lateness_survives_the_return(atlas, member):
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    due = loan.due_on
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 25))
    loan.refresh_from_db()

    assert loan.due_on == due, "the due date is untouched by the return"
    assert loan.days_overdue() == 10
    assert loan.fine == Decimal("5.0000")


def test_parity_fines_exist_at_all(atlas, member):
    """
    **Improve** on MKS, which had **no fine fields anywhere** — a direct
    consequence of overdue being uncomputable once the due date was overwritten.
    """
    field_names = {f.name for f in Loan._meta.get_fields()}
    assert {"fine", "fine_waived"} <= field_names

    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.return_book(loan=loan, returned_on=date(2026, 3, 20))
    loan.refresh_from_db()
    assert loan.fine > Decimal("0")


def test_parity_outstanding_has_no_separate_flag():
    """
    **Deprecate** MKS. `book_issues.is_returned int(11)` was a boolean as an
    integer, kept beside the date it duplicated — two facts that could disagree.
    Here `returned_on IS NULL` *is* the definition.
    """
    field_names = {f.name for f in Loan._meta.get_fields()}
    assert "is_returned" not in field_names


# --------------------------------------------------------------- the data


def test_parity_availability_is_derived_not_stored(atlas, member):
    """
    **Deprecate** MKS. `books.available varchar(10) DEFAULT 'yes'` sat beside
    `books.qty` with nothing keeping the two in step.
    """
    field_names = {f.name for f in Book._meta.get_fields()}
    assert "available" not in field_names

    assert library_service.copies_available(atlas) == 2
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    assert library_service.copies_available(atlas) == 1


def test_parity_book_money_is_decimal_not_float():
    """**Deprecate** MKS (BR-FIN-004). `books.perunitcost float(10,2)`."""
    field = Book._meta.get_field("unit_cost")
    assert field.get_internal_type() == "DecimalField"
    assert (field.max_digits, field.decimal_places) == (18, 4)


def test_parity_flags_are_booleans():
    """
    **Deprecate** MKS. `books.is_active varchar(255) DEFAULT 'no'` — a boolean
    in a 255-character column, defaulting to *inactive*.
    """
    field = Book._meta.get_field("is_active")
    assert field.get_internal_type() == "BooleanField"
    assert field.default is True


def test_parity_timestamps_are_timestamps():
    """
    **Deprecate** MKS. `books.updated_at varchar(100)` beside a real
    `created_at timestamp`.
    """
    assert Book._meta.get_field("updated_at").get_internal_type() == "DateTimeField"


def test_parity_a_member_is_not_a_polymorphic_string(learner, teacher):
    """
    ★ **Deprecate** MKS. The membership table — spelled **`libarary_members`**
    in production — held `member_type varchar(50)` and `member_id int(11)`: a
    polymorphic key into either `students` or `staff` that no foreign key could
    protect and no join could safely follow.
    """
    from django.db import IntegrityError, transaction

    field_names = {f.name for f in LibraryMember._meta.get_fields()}
    assert "member_type" not in field_names
    assert LibraryMember._meta.get_field("learner").one_to_one
    assert LibraryMember._meta.get_field("staff").one_to_one

    # And the database refuses anything but exactly one.
    with pytest.raises(IntegrityError), transaction.atomic():
        LibraryMember.objects.create(card_no="LCX", joined_on=date(2026, 1, 1))


def test_parity_no_raw_sql_interpolation():
    """
    **Deprecate** MKS. `Bookissue_model::getAvailQuantity()` and
    `::checkAvailQuantity()` both build SQL by interpolation —
    `WHERE books.id=$id` — an injection in a method reachable from a form.

    Availability here is an ORM aggregate.
    """
    import inspect

    source = inspect.getsource(library_service.copies_available)
    assert "raw(" not in source
    assert "%s" not in source and "$" not in source


# ------------------------------------------------------------- new rules


def test_parity_a_borrowing_limit_exists(atlas, single_copy, member):
    """**Improve** on MKS, which had no limit — a member could take everything."""
    from apps.library.models import Book as BookModel
    from apps.library.services.library_service import LibraryError

    third = BookModel.objects.create(
        accession_no="LIB0009", title="Third", total_copies=1
    )
    library_service.issue_book(book=atlas, member=member, issued_on=date(2026, 3, 1))
    library_service.issue_book(book=single_copy, member=member, issued_on=date(2026, 3, 1))
    with pytest.raises(LibraryError) as exc:
        library_service.issue_book(book=third, member=member, issued_on=date(2026, 3, 1))
    assert exc.value.code == "borrowing_limit_reached"


def test_parity_a_lost_book_closes_its_loan(atlas, member):
    """
    **Improve** on MKS, which had no notion of a lost book at all — the copy
    would have counted as out forever, permanently understating availability.
    """
    loan = library_service.issue_book(
        book=atlas, member=member, issued_on=date(2026, 3, 1)
    )
    library_service.mark_lost(loan=loan)
    assert library_service.copies_available(atlas) == 2
    loan.refresh_from_db()
    assert loan.fine == Decimal("35.0000")


# -------------------------------------------------------------- permissions


def test_parity_returning_a_book_is_authorised(seeded):
    """
    ★ **Deprecate** MKS. `Member::bookreturn()` had **no permission check at
    all** — any authenticated user could mark any loan returned — and
    `Member::issue()` gated a *write* on `can_view`.
    """
    from apps.accounts.models import PermissionModule, Role

    for code in ("library.book", "library.issue", "library.member", "library.report"):
        assert PermissionModule.objects.filter(code=code, is_active=True).exists()

    # Waiving a fine is an approve action, so the module supports it.
    assert PermissionModule.objects.get(code="library.issue").supports_approve

    teacher_role = Role.objects.get(code="teacher")
    assert not teacher_role.permissions.filter(
        module__code__startswith="library."
    ).exists()

    librarian = Role.objects.get(code="librarian")
    assert librarian.permissions.filter(
        module__code="library.issue", can_change=True
    ).exists()
