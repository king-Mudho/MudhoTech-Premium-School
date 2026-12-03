"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.currency.models import ExchangeRate
from apps.schoolsettings.models import Currency

pytestmark = pytest.mark.django_db


def test_list_currencies(admin_client, usd, zar):
    r = admin_client.get(reverse("v1:schoolsettings:currency-list"))
    assert r.status_code == 200
    codes = {row["code"] for row in r.data["results"]}
    assert {"USD", "ZAR"} <= codes


def test_base_currency_endpoint(admin_client, usd):
    r = admin_client.get(reverse("v1:schoolsettings:currency-base"))
    assert r.status_code == 200
    assert r.data["code"] == "USD" and r.data["is_base"] is True


def test_is_base_cannot_be_set_through_the_normal_update(admin_client, usd, zar):
    """It is read-only on the serializer; moving the base has its own endpoint."""
    r = admin_client.patch(
        reverse("v1:schoolsettings:currency-detail", args=[zar.pk]),
        {"is_base": True},
        format="json",
    )
    assert r.status_code == 200
    zar.refresh_from_db()
    assert zar.is_base is False


def test_set_base_endpoint_is_blocked_once_rates_exist(admin_client, usd, zar, zar_rate):
    r = admin_client.post(reverse("v1:schoolsettings:currency-set-base", args=[zar.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "base_currency_change_blocked"


def test_school_profile_cannot_independently_reassign_base_currency(admin_client, usd, zar):
    from apps.schoolsettings.models import School

    school = School.load()
    school.base_currency = usd
    school.save(update_fields=["base_currency", "updated_at"])
    response = admin_client.patch(reverse("v1:schoolsettings:school"), {"base_currency": zar.pk}, format="json")
    assert response.status_code == 200
    school.refresh_from_db()
    assert school.base_currency_id == usd.pk
    assert Currency.objects.get(pk=usd.pk).is_base


# ------------------------------------------------------------- exchange rates


def test_accountant_can_record_a_rate(accountant_client, zar):
    r = accountant_client.post(
        reverse("v1:currency:exchange-rate-list"),
        {"currency": zar.pk, "rate": "18.75", "effective_from": "2026-02-01"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["rate"] == "18.75000000"
    assert isinstance(r.data["rate"], str), "API_CONVENTIONS §8 — decimals are strings"


def test_cashier_can_read_rates_but_not_set_them(cashier_client, zar, zar_rate):
    assert cashier_client.get(reverse("v1:currency:exchange-rate-list")).status_code == 200
    r = cashier_client.post(
        reverse("v1:currency:exchange-rate-list"),
        {"currency": zar.pk, "rate": "25", "effective_from": "2026-02-01"},
        format="json",
    )
    assert r.status_code == 403


def test_teacher_cannot_see_rates_at_all(teacher_client, zar, zar_rate):
    """
    MKS gated the rate screens on the Academics `section` permission, so a class
    teacher could open — and delete — the bank rates.
    """
    assert teacher_client.get(reverse("v1:currency:exchange-rate-list")).status_code == 403


def test_rates_cannot_be_edited_or_deleted_through_the_api(accountant_client, zar_rate):
    """Append-only. Legacy overwrote in place and lost the previous rate."""
    url = reverse("v1:currency:exchange-rate-detail", args=[zar_rate.pk])
    assert accountant_client.patch(url, {"rate": "99"}, format="json").status_code == 405
    assert accountant_client.delete(url).status_code == 405


def test_a_rate_for_the_base_currency_is_rejected(accountant_client, usd):
    r = accountant_client.post(
        reverse("v1:currency:exchange-rate-list"),
        {"currency": usd.pk, "rate": "1", "effective_from": "2026-02-01"},
        format="json",
    )
    assert r.status_code == 400


def test_current_rates_endpoint(admin_client, usd, zar, zar_rate, zwl, zwl_rate):
    r = admin_client.get(
        reverse("v1:currency:exchange-rate-current"), {"on_date": "2026-06-01"}
    )
    assert r.status_code == 200
    assert r.data["base_currency"] == "USD"
    rows = {row["currency"]: row for row in r.data["results"]}
    assert rows["USD"]["rate"] == "1.00000000" and rows["USD"]["is_base"] is True
    assert rows["ZAR"]["rate"] == "18.00000000"
    assert rows["ZWL"]["rate"] == "2000.00000000"


def test_current_rates_flags_a_currency_with_no_rate(admin_client, usd, zar):
    """
    Surfaced rather than silently zeroed — legacy's null `home_rate` multiplied
    out to 0 and the money vanished from the report.
    """
    r = admin_client.get(
        reverse("v1:currency:exchange-rate-current"), {"on_date": "2026-06-01"}
    )
    rows = {row["currency"]: row for row in r.data["results"]}
    assert rows["ZAR"]["missing"] is True and rows["ZAR"]["rate"] is None


def test_current_rates_rejects_a_malformed_date(admin_client, usd):
    r = admin_client.get(
        reverse("v1:currency:exchange-rate-current"), {"on_date": "31-03-2023"}
    )
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


def test_current_rates_csv_export(admin_client, usd, zar, zar_rate):
    r = admin_client.get(
        reverse("v1:currency:exchange-rate-current"),
        {"on_date": "2026-06-01", "export": "csv"},
    )
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    body = r.content.decode()
    assert "Units per 1 USD" in body and "ZAR" in body


def test_rate_history_shows_every_rate_ever_recorded(admin_client, zar):
    for day, rate in [("2026-01-01", "18"), ("2026-03-01", "19"), ("2026-06-01", "20")]:
        ExchangeRate.objects.create(
            currency=zar, rate=Decimal(rate), effective_from=date.fromisoformat(day)
        )
    r = admin_client.get(reverse("v1:currency:exchange-rate-history"), {"currency": "zar"})
    assert r.status_code == 200
    assert [row["rate"] for row in r.data["results"]] == [
        "20.00000000",
        "19.00000000",
        "18.00000000",
    ]


def test_rate_history_csv_export(admin_client, zar, zar_rate):
    r = admin_client.get(
        reverse("v1:currency:exchange-rate-history"), {"currency": "ZAR", "export": "csv"}
    )
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"


# ---------------------------------------------------------------- conversion


def test_convert_endpoint(admin_client, usd, zar, zar_rate):
    r = admin_client.post(
        reverse("v1:currency:convert"),
        {
            "amount": "180",
            "from_currency": "ZAR",
            "to_currency": "USD",
            "on_date": "2026-06-01",
        },
        format="json",
    )
    assert r.status_code == 200
    assert r.data["converted"] == "10.0000"
    assert isinstance(r.data["converted"], str)


def test_convert_without_a_rate_is_a_409_not_a_zero(admin_client, usd, zar):
    r = admin_client.post(
        reverse("v1:currency:convert"),
        {"amount": "180", "from_currency": "ZAR", "to_currency": "USD"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "no_exchange_rate"


def test_convert_rejects_an_unknown_currency(admin_client, usd):
    r = admin_client.post(
        reverse("v1:currency:convert"),
        {"amount": "10", "from_currency": "XXX", "to_currency": "USD"},
        format="json",
    )
    assert r.status_code == 400


# ------------------------------------------------------- rate integrity report


def test_rate_integrity_flags_an_active_currency_with_no_rate(
    accountant_client, usd, zar
):
    r = accountant_client.get(reverse("v1:currency:rate-integrity"))
    assert r.status_code == 200
    issues = {(row["currency"], row["issue"]) for row in r.data["results"]}
    assert ("ZAR", "no_rate") in issues


def test_rate_integrity_flags_a_stale_current_rate(accountant_client, usd, zar):
    ExchangeRate.objects.create(
        currency=zar, rate=Decimal("18"), effective_from=date(2020, 1, 1)
    )
    r = accountant_client.get(reverse("v1:currency:rate-integrity"))
    issues = {(row["currency"], row["issue"]) for row in r.data["results"]}
    assert ("ZAR", "stale_current") in issues


def test_rate_integrity_is_clean_when_rates_are_current(accountant_client, usd, zar):
    from django.utils import timezone

    ExchangeRate.objects.create(
        currency=zar, rate=Decimal("18"), effective_from=timezone.localdate()
    )
    r = accountant_client.get(reverse("v1:currency:rate-integrity"))
    # Scoped to ZAR: the seeded catalogue ships other currencies of its own, and
    # this test is about a currency whose rate is current, not about the seed.
    assert [row for row in r.data["results"] if row["currency"] == "ZAR"] == []


def test_rate_integrity_csv_export(accountant_client, usd, zar):
    r = accountant_client.get(reverse("v1:currency:rate-integrity"), {"export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"


def test_rate_integrity_is_not_public(teacher_client, usd, zar):
    assert teacher_client.get(reverse("v1:currency:rate-integrity")).status_code == 403
