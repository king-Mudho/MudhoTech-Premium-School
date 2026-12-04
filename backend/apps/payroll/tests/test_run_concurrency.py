"""Approving a run twice at the same moment must post it once."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.core.management import call_command
from django.db import close_old_connections, connections

from apps.finance.models import JournalEntry
from apps.payroll.models import PayrollRun
from apps.payroll.services import payroll_service
from apps.payroll.services.payroll_service import PayrollError


@pytest.fixture
def seeded_now(transactional_db):
    # A transactional test empties the database first; seed before any
    # fixture that needs number sequences.
    call_command("seed_foundation", verbosity=0)
    call_command("seed_chart_of_accounts", verbosity=0)


@pytest.mark.django_db(transaction=True)
def test_a_run_approved_twice_at_once_posts_once(seeded_now):
    """BR-PAY-009."""
    from datetime import date
    from decimal import Decimal

    from apps.finance.models import FiscalPeriod
    from apps.payroll.models import SalaryStructure
    from apps.staff.services import staff_service

    FiscalPeriod.objects.create(name="2026", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31))
    teacher = staff_service.onboard_staff(first_name="Tendai", last_name="Moyo", email="t.moyo@example.com")
    SalaryStructure.objects.create(staff=teacher, effective_from=date(2026, 1, 1), basic_salary=Decimal("1000"))
    run = payroll_service.create_run(period_start=date(2026, 3, 1), period_end=date(2026, 3, 31))
    payroll_service.generate_payslip(run=run, staff=teacher)
    barrier = Barrier(2, timeout=10)

    def approve():
        close_old_connections()
        try:
            barrier.wait()
            try:
                payroll_service.approve_run(run=PayrollRun.objects.get(pk=run.pk))
                return "approved"
            except PayrollError as exc:
                return exc.code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(lambda _: approve(), range(2)))
    assert outcomes == ["approved", "run_not_draft"]
    assert JournalEntry.objects.filter(reference=f"PAY-{run.pk}").count() == 1
