"""Closing a period and posting into it at the same moment must take turns."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from django.core.management import call_command
from django.db import close_old_connections, connections

from apps.finance.models import EntryStatus, FiscalPeriod, JournalEntry
from apps.finance.services import posting_service
from apps.finance.services.posting_service import FinanceError


@pytest.mark.django_db(transaction=True)
def test_nothing_posts_into_a_period_while_it_is_being_closed(chart, period):
    """BR-FIN-017."""
    call_command("seed_foundation", verbosity=0)
    barrier = Barrier(2, timeout=10)

    def run(action):
        close_old_connections()
        try:
            barrier.wait()
            try:
                if action == "close":
                    posting_service.close_period(period=FiscalPeriod.objects.get(pk=period.pk))
                    return "closed"
                posting_service.create_entry(entry_date=date(2026, 3, 1), narration="Fees banked", lines=[
                    {"account": chart["1100"], "debit": "10"}, {"account": chart["4000"], "credit": "10"}])
                return "posted"
            except FinanceError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(run, ["close", "post"]))
    period.refresh_from_db()
    assert period.is_closed
    posted = JournalEntry.objects.filter(period=period, status=EntryStatus.POSTED)
    # Either the entry posted before the close, or it was refused after it;
    # never posted into a period already recorded as closed.
    assert outcomes in (["closed", "posted"], ["closed", "period_closed"])
    assert all(e.posted_at <= period.closed_at for e in posted)
