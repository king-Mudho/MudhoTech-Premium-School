from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections, connections

from apps.library.models import Book, LibraryMember, Loan
from apps.library.services import library_service


@pytest.mark.django_db(transaction=True)
def test_two_titles_cannot_exceed_one_members_borrowing_limit(member, atlas, single_copy):
    member.borrowing_limit = 1
    member.save(update_fields=["borrowing_limit"])
    barrier = Barrier(2)

    def issue(book_id):
        close_old_connections()
        try:
            book = Book.objects.get(pk=book_id)
            borrower = LibraryMember.objects.get(pk=member.pk)
            barrier.wait(timeout=10)
            try:
                library_service.issue_book(book=book, member=borrower)
                return "issued"
            except library_service.LibraryError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(issue, [atlas.pk, single_copy.pk]))
    assert sorted(outcomes) == ["borrowing_limit_reached", "issued"]
    assert Loan.objects.filter(member=member, returned_on__isnull=True).count() == 1
