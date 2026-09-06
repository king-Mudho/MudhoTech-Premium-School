"""
The permission model, across module boundaries.

Every module tests its own permissions. What no module can test is whether the
*separation* holds — that a cashier who may take money may not also post a
journal, and that a teacher who may enter marks may not read a fee balance.

That separation is the whole answer to the legacy system's central defect: 47
controllers borrowing Academics' `class` code, so anyone who could see a class
list could reach payroll, the ledger and the discipline register.

These tests go through the **API**, not the services, because that is where the
permission layer actually sits — a service-level test would prove nothing about
what an HTTP caller can reach.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.billing.services import invoicing_service
from apps.finance.models import Account

pytestmark = pytest.mark.django_db

#: Endpoints that must be unreachable to an anonymous caller. Sampled across the
#: whole surface rather than exhaustively — the point is that the default is
#: closed, and one open door anywhere disproves it.
GUARDED = [
    "/api/v1/learners/learners/",
    "/api/v1/billing/invoices/",
    "/api/v1/billing/payments/",
    "/api/v1/finance/trial-balance/",
    "/api/v1/finance/entries/",
    "/api/v1/payroll/payslips/",
    "/api/v1/hr/staff/",
    "/api/v1/examinations/results/",
    "/api/v1/auth/users/",
    "/api/v1/discipline/incidents/",
]


@pytest.mark.parametrize("path", GUARDED)
def test_an_anonymous_caller_reaches_nothing(client, path):
    """
    The default is closed.

    Legacy answered an unauthenticated request with `302 -> HTML 200`, so a
    client could not tell a denial from a success — and a permission failure
    looked exactly like an empty list.
    """
    response = client.get(path)
    assert response.status_code in (401, 403), (
        f"{path} answered {response.status_code} to an anonymous caller"
    )


def test_a_cashier_may_take_money_but_not_post_a_journal(
    school, cashier_client
):
    """
    ★ Separation of duties, the reason the role exists.

    Whoever handles cash must not also be able to write the entry that hides a
    shortfall. Legacy had no such split — every finance screen sat behind the
    same borrowed code.
    """
    invoicing_service.raise_invoice(
        enrolment=school["enrolments"][0], structure=school["structure"],
        issued_on=date(2026, 1, 12),
    )

    taken = cashier_client.post(
        "/api/v1/billing/payments/",
        {
            "learner": school["enrolments"][0].learner_id,
            "amount": "100.00",
            "received_on": "2026-01-20",
            "method": "cash",
        },
        format="json",
    )
    assert taken.status_code == 201, taken.data

    posted = cashier_client.post(
        "/api/v1/finance/entries/",
        {
            "entry_date": "2026-01-20",
            "narration": "Adjustment",
            "lines": [
                {"account": school["chart"]["1000"].pk, "debit": "100.00"},
                {"account": school["chart"]["4000"].pk, "credit": "100.00"},
            ],
        },
        format="json",
    )
    assert posted.status_code == 403, (
        "a cashier was able to write a journal entry"
    )


def test_a_teacher_may_enter_marks_but_not_read_a_fee_balance(
    school, teacher_client
):
    """
    ★ The legacy defect this most directly answers.

    In MKS a teacher held Academics' `class` code, and 47 controllers checked
    that same code — including fees. Marking a register gave you the school's
    debtor list.
    """
    marks = teacher_client.get("/api/v1/examinations/results/")
    assert marks.status_code == 200

    for path in (
        "/api/v1/billing/invoices/",
        "/api/v1/billing/payments/",
        "/api/v1/finance/trial-balance/",
        "/api/v1/payroll/payslips/",
    ):
        response = teacher_client.get(path)
        assert response.status_code == 403, (
            f"a teacher reached {path} ({response.status_code})"
        )


def test_an_accountant_reads_the_ledger_but_not_the_discipline_register(
    school, accountant_client
):
    """Separation runs both ways: finance is not a master key either."""
    assert accountant_client.get("/api/v1/finance/trial-balance/").status_code == 200
    assert accountant_client.get("/api/v1/discipline/incidents/").status_code == 403


def test_a_read_only_grant_does_not_carry_a_write(school, accountant_client):
    """
    `payroll.payslip: RO` means exactly read-only.

    A grant that silently widened to write is how "view the payroll" becomes
    "change the payroll", and it is invisible until somebody tries.
    """
    assert accountant_client.get("/api/v1/payroll/payslips/").status_code == 200

    response = accountant_client.post(
        "/api/v1/payroll/payslips/", {"staff": school["staff"].pk}, format="json"
    )
    assert response.status_code == 403


def test_approve_is_not_included_in_a_read_write_grant(school, admin_client):
    """
    ★ The distinction the whole permission model turns on.

    `admin` holds `finance.*: RW`. RW is view+add+change+delete — it is **not**
    approve, and closing a period is an approve action. Legacy had four actions
    and no notion of authorisation at all, so anyone who could edit could also
    authorise.
    """
    period = school["period"]

    assert admin_client.get("/api/v1/finance/periods/").status_code == 200

    response = admin_client.post(f"/api/v1/finance/periods/{period.pk}/close/")
    assert response.status_code == 403, (
        "an RW grant carried `approve`; the two are not distinct"
    )


def test_the_same_action_is_allowed_for_the_role_that_should_hold_it(
    school, accountant_client
):
    """The other half of the previous test: the split is real, not just strict."""
    response = accountant_client.post(
        f"/api/v1/finance/periods/{school['period'].pk}/close/"
    )
    assert response.status_code == 200, response.data


def test_a_deactivated_user_loses_access_on_the_next_request(school, cashier):
    """
    ★ Deactivation has to bite at the next request, not at the next login.

    Legacy checked `is_active` when a session was created and never again, so a
    dismissed employee kept working — and kept taking money — until they closed
    the browser.

    This test signs in for real rather than using `force_authenticate`, which
    injects the user past the authentication layer and would make the assertion
    pass whatever the layer does.
    """
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.login(username=cashier.username, password="integration-pass")
    assert client.get("/api/v1/billing/payments/").status_code == 200

    cashier.is_active = False
    cashier.save(update_fields=["is_active"])

    assert client.get("/api/v1/billing/payments/").status_code in (401, 403), (
        "a deactivated user kept their session"
    )


def test_an_unknown_module_code_denies_rather_than_allows(school, admin):
    """
    ★ The permission layer fails closed.

    This is the property that makes the other 28 modules' checks trustworthy: a
    typo in a `permission_module` string must deny everyone, not admit everyone.
    Legacy's equivalent — a code missing from `permission_category` — denied
    everyone but Super Admin, which is the same instinct, arrived at by accident.
    """
    assert admin.has_module_action("billing.invoice", "view") is True
    assert admin.has_module_action("billing.invoicce", "view") is False
    assert admin.has_module_action("no_such_module", "view") is False
    assert admin.has_module_action("billing.invoice", "teleport") is False
