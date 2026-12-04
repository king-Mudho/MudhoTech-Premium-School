"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.finance.models import EntryStatus, JournalEntry
from apps.finance.services import posting_service

pytestmark = pytest.mark.django_db


def _payload(chart, amount="1000", post=True, on="2026-03-01"):
    return {
        "entry_date": on,
        "narration": "Fees banked",
        "lines": [
            {"account": chart["1100"].pk, "debit": amount},
            {"account": chart["4000"].pk, "credit": amount},
        ],
        "post": post,
    }


# ------------------------------------------------------------------ accounts


def test_list_accounts(accountant_client, chart):
    r = accountant_client.get(reverse("v1:finance:account-list"))
    assert r.status_code == 200
    assert r.data["count"] >= 20


def test_account_balance_endpoint(accountant_client, chart, period, bank):
    posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Deposit",
        lines=[
            {"account": chart["1100"], "debit": Decimal("1000")},
            {"account": chart["4000"], "credit": Decimal("1000")},
        ],
    )
    r = accountant_client.get(reverse("v1:finance:account-balance", args=[bank.pk]))
    assert r.status_code == 200
    assert r.data["balance"] == "1000.0000"
    assert isinstance(r.data["balance"], str), "API_CONVENTIONS §8"


def test_an_account_with_postings_cannot_be_deleted(accountant_client, chart, period, bank):
    posting_service.create_entry(
        entry_date=date(2026, 3, 1),
        narration="Deposit",
        lines=[
            {"account": chart["1100"], "debit": Decimal("100")},
            {"account": chart["4000"], "credit": Decimal("100")},
        ],
    )
    r = accountant_client.delete(reverse("v1:finance:account-detail", args=[bank.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "account_has_postings"


def test_a_bank_account_must_also_be_a_cash_account(accountant_client, chart):
    r = accountant_client.post(
        reverse("v1:finance:account-list"),
        {
            "code": "1150",
            "name": "Bank — Savings",
            "type": chart["1100"].type_id,
            "is_bank_account": True,
            "is_cash_account": False,
        },
        format="json",
    )
    assert r.status_code == 400


# ------------------------------------------------------------------- entries


def test_create_a_balanced_entry(accountant_client, chart, period):
    r = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    assert r.status_code == 201, r.data
    assert r.data["status"] == "posted"
    assert r.data["total_debit"] == "1000.0000"
    assert r.data["is_balanced"] is True
    assert len(r.data["lines"]) == 2


def test_an_unbalanced_entry_is_a_409(accountant_client, chart, period):
    payload = _payload(chart)
    payload["lines"][1]["credit"] = "900"
    r = accountant_client.post(
        reverse("v1:finance:entry-list"), payload, format="json"
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "entry_not_balanced"


def test_a_single_line_entry_is_rejected_by_the_serializer(accountant_client, chart, period):
    payload = _payload(chart)
    payload["lines"] = payload["lines"][:1]
    r = accountant_client.post(
        reverse("v1:finance:entry-list"), payload, format="json"
    )
    assert r.status_code == 400


def test_entries_cannot_be_edited(accountant_client, chart, period):
    created = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    url = reverse("v1:finance:entry-detail", args=[created.data["id"]])
    assert accountant_client.patch(url, {"narration": "x"}, format="json").status_code == 405
    assert accountant_client.put(url, {}, format="json").status_code == 405


def test_a_posted_entry_cannot_be_deleted(accountant_client, chart, period):
    created = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.delete(
        reverse("v1:finance:entry-detail", args=[created.data["id"]])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "not_a_draft"


def test_a_draft_can_be_deleted(accountant_client, chart, period):
    created = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart, post=False), format="json"
    )
    r = accountant_client.delete(
        reverse("v1:finance:entry-detail", args=[created.data["id"]])
    )
    assert r.status_code == 204


def test_post_a_draft_through_the_api(accountant_client, chart, period):
    created = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart, post=False), format="json"
    )
    r = accountant_client.post(
        reverse("v1:finance:entry-post-entry", args=[created.data["id"]])
    )
    assert r.status_code == 200 and r.data["status"] == "posted"


def test_reverse_an_entry_through_the_api(accountant_client, chart, period):
    created = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.post(
        reverse("v1:finance:entry-reverse", args=[created.data["id"]]),
        {"on_date": "2026-04-01"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["source"] == "reversal"
    assert r.data["entry_date"] == "2026-04-01"
    assert JournalEntry.objects.get(pk=created.data["id"]).status == EntryStatus.REVERSED


# ------------------------------------------------------------------- periods


def test_close_a_period(accountant_client, period):
    r = accountant_client.post(reverse("v1:finance:period-close", args=[period.pk]))
    assert r.status_code == 200 and r.data["is_closed"] is True


def test_closing_with_drafts_is_a_409(accountant_client, chart, period):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart, post=False), format="json"
    )
    r = accountant_client.post(reverse("v1:finance:period-close", args=[period.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "period_has_drafts"


def test_posting_into_a_closed_period_is_a_409(accountant_client, chart, period):
    accountant_client.post(reverse("v1:finance:period-close", args=[period.pk]))
    r = accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "period_closed"


# ------------------------------------------------------------------- reports


def test_trial_balance_endpoint(accountant_client, chart, period):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.get(reverse("v1:finance:trial-balance"))
    assert r.status_code == 200
    assert r.data["balanced"] is True
    assert r.data["total_debit"] == "1000.0000"
    assert isinstance(r.data["rows"][0]["debit"], str)


def test_trial_balance_csv_export(accountant_client, chart, period):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.get(reverse("v1:finance:trial-balance"), {"export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


def test_general_ledger_endpoint(accountant_client, chart, period, bank):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.get(reverse("v1:finance:ledger"), {"account": bank.pk})
    assert r.status_code == 200
    assert r.data["closing_balance"] == "1000.0000"


def test_general_ledger_requires_an_account(accountant_client, chart, period):
    r = accountant_client.get(reverse("v1:finance:ledger"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "account_required"


def test_cash_book_without_an_account_is_the_cash_position(
    accountant_client, chart, period
):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.get(reverse("v1:finance:cash-book"))
    assert r.status_code == 200
    assert r.data["total"] == "1000.0000"


def test_cash_book_rejects_a_non_cash_account(accountant_client, chart, period, receivable):
    r = accountant_client.get(
        reverse("v1:finance:cash-book"), {"account": receivable.pk}
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "not_a_cash_account"


def test_income_statement_endpoint(accountant_client, chart, period):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.get(
        reverse("v1:finance:income-statement"),
        {"date_from": "2026-01-01", "date_to": "2026-12-31"},
    )
    assert r.status_code == 200
    assert r.data["total_income"] == "1000.0000"
    assert r.data["surplus"] == "1000.0000"


def test_income_statement_requires_a_date_range(accountant_client, chart, period):
    r = accountant_client.get(reverse("v1:finance:income-statement"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "date_range_required"


def test_balance_sheet_endpoint(accountant_client, chart, period):
    accountant_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    r = accountant_client.get(reverse("v1:finance:balance-sheet"), {"as_of": "2026-12-31"})
    assert r.status_code == 200
    assert r.data["balanced"] is True


def test_a_malformed_date_is_a_400(accountant_client, chart, period):
    r = accountant_client.get(reverse("v1:finance:trial-balance"), {"date_from": "01-03-2026"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# --------------------------------------------------------------- permissions


def test_a_teacher_sees_no_finance_at_all(teacher_client, chart, period):
    """
    MKS gated every finance controller on `hasPrivilege('class', ...)` — the
    **Academics class** permission — so a class teacher could open, edit and
    delete the general ledger, cash book and bank reconciliation.
    """
    for name in ["account-list", "entry-list", "period-list", "reconciliation-list"]:
        assert teacher_client.get(reverse(f"v1:finance:{name}")).status_code == 403
    for name in ["trial-balance", "ledger", "cash-book", "balance-sheet"]:
        assert teacher_client.get(reverse(f"v1:finance:{name}")).status_code == 403


def test_a_cashier_can_open_the_cash_book(cashier_client, chart, period):
    """
    Blueprint §4.3: MKS's Cashier could not open the Cash Book — the module the
    role exists to operate — because the controller checked `class`.
    """
    assert cashier_client.get(reverse("v1:finance:cash-book")).status_code == 200


def test_a_cashier_cannot_post_journal_entries(cashier_client, chart, period):
    r = cashier_client.post(
        reverse("v1:finance:entry-list"), _payload(chart), format="json"
    )
    assert r.status_code == 403


# ----------------------------------------------------------- reconciliation


def test_reconciliation_flow_through_the_api(accountant_client, chart, period, bank):
    entry = posting_service.create_entry(
        entry_date=date(2026, 3, 5),
        narration="Deposit",
        lines=[
            {"account": chart["1100"], "debit": Decimal("1000")},
            {"account": chart["4000"], "credit": Decimal("1000")},
        ],
    )
    created = accountant_client.post(
        reverse("v1:finance:reconciliation-list"),
        {
            "account": bank.pk,
            "statement_date": "2026-03-31",
            "statement_balance": "1000",
        },
        format="json",
    )
    assert created.status_code == 201
    rec_id = created.data["id"]

    summary = accountant_client.get(
        reverse("v1:finance:reconciliation-summary", args=[rec_id])
    )
    assert summary.data["difference"] == "1000.0000"

    cleared = accountant_client.post(
        reverse("v1:finance:reconciliation-clear", args=[rec_id]),
        {"line": entry.lines.get(account=bank).pk},
        format="json",
    )
    assert cleared.data["difference"] == "0.0000"
    assert cleared.data["reconciled"] is True

    done = accountant_client.post(
        reverse("v1:finance:reconciliation-complete", args=[rec_id])
    )
    assert done.status_code == 200 and done.data["status"] == "completed"


def test_completing_an_unbalanced_reconciliation_is_a_409(
    accountant_client, chart, period, bank
):
    created = accountant_client.post(
        reverse("v1:finance:reconciliation-list"),
        {"account": bank.pk, "statement_date": "2026-03-31", "statement_balance": "999"},
        format="json",
    )
    r = accountant_client.post(
        reverse("v1:finance:reconciliation-complete", args=[created.data["id"]])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "reconciliation_not_balanced"


# ------------------------------------------------------------------ settings


def test_finance_settings_default_to_not_auto_posting(accountant_client):
    r = accountant_client.get(reverse("v1:finance:settings"))
    assert r.status_code == 200 and r.data["auto_post_billing"] is False


def test_finance_settings_can_be_switched_on(admin_client):
    r = admin_client.patch(
        reverse("v1:finance:settings"), {"auto_post_billing": True}, format="json"
    )
    assert r.status_code == 200 and r.data["auto_post_billing"] is True


# ------------------------------------------------------ period boundaries (BR-FIN-017)


def test_a_period_cannot_overlap_another(accountant_client, period):
    """
    Two periods covering the same day would let a posting land in the open one
    while the other is closed, so closing the books would not hold.
    """
    url = reverse("v1:finance:period-list")
    r = accountant_client.post(url, {"name": "Dec 2026", "start_date": "2026-12-01", "end_date": "2027-01-31"}, format="json")
    assert r.status_code == 400
    assert "overlap" in str(r.data).lower() and "2026" in str(r.data)
    ok = accountant_client.post(url, {"name": "2027", "start_date": "2027-01-01", "end_date": "2027-12-31"}, format="json")
    assert ok.status_code == 201


def test_moving_a_period_onto_another_is_refused(accountant_client, period, prior_period):
    r = accountant_client.patch(reverse("v1:finance:period-detail", args=[prior_period.pk]),
                                {"end_date": "2026-01-31"}, format="json")
    assert r.status_code == 400 and "overlap" in str(r.data).lower()


def test_a_closed_period_dates_cannot_change(accountant_client, period):
    accountant_client.post(reverse("v1:finance:period-close", args=[period.pk]))
    r = accountant_client.patch(reverse("v1:finance:period-detail", args=[period.pk]),
                                {"end_date": "2026-06-30"}, format="json")
    assert r.status_code == 400
    period.refresh_from_db()
    assert period.end_date == date(2026, 12, 31)


def test_a_period_cannot_shrink_away_from_its_entries(accountant_client, chart, period):
    accountant_client.post(reverse("v1:finance:entry-list"), _payload(chart, on="2026-11-15"), format="json")
    r = accountant_client.patch(reverse("v1:finance:period-detail", args=[period.pk]),
                                {"end_date": "2026-10-31"}, format="json")
    assert r.status_code == 400 and "entries" in str(r.data).lower()
    renamed = accountant_client.patch(reverse("v1:finance:period-detail", args=[period.pk]),
                                      {"name": "FY 2026"}, format="json")
    assert renamed.status_code == 200
