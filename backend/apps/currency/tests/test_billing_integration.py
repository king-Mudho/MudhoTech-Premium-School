"""
Taking a payment in a currency that is not the base.

This is the point of the whole module: a Zimbabwean school quotes fees in USD and
is handed ZAR, ZWL or mobile money across the counter. Legacy stored the tendered
figure and re-converted it at report time; here the conversion happens once, at
receipt, and the rate used is pinned to the payment row.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.billing.models import Payment
from apps.billing.services import payment_service
from apps.currency.models import ExchangeRate
from apps.schoolsettings.models import Currency

pytestmark = pytest.mark.django_db


@pytest.fixture
def zar_at_18(db):
    """USD base, ZAR at 18 — legacy's actual production rate."""
    Currency.objects.filter(is_base=True).exclude(code="USD").update(is_base=False)
    Currency.objects.update_or_create(
        code="USD",
        defaults={"name": "US Dollar", "symbol": "$", "is_base": True, "is_active": True},
    )
    zar, _ = Currency.objects.update_or_create(
        code="ZAR",
        defaults={"name": "Rand", "symbol": "R", "is_base": False, "is_active": True},
    )
    ExchangeRate.objects.create(
        currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1)
    )
    return zar


def test_a_payment_in_base_currency_stores_no_tender_fields(learner, seeded):
    payment = payment_service.receive_payment(learner=learner, amount=Decimal("100"))
    assert payment.amount == Decimal("100.0000")
    assert payment.tender_currency_id is None
    assert payment.tender_amount is None
    assert payment.exchange_rate_id is None


def test_a_foreign_payment_is_converted_and_the_rate_pinned(learner, seeded, zar_at_18):
    """1800 ZAR at 18 is 100 USD. The base amount is what allocations use."""
    payment = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar_at_18,
        received_on=date(2026, 3, 15),
    )
    assert payment.tender_amount == Decimal("1800.0000")
    assert payment.tender_currency_id == zar_at_18.pk
    assert payment.amount == Decimal("100.0000")
    assert payment.exchange_rate.rate == Decimal("18")


def test_the_receipt_does_not_change_when_a_new_rate_is_entered(
    learner, seeded, zar_at_18
):
    """
    ★ The defect this module exists to fix.

    Legacy re-looked-up the rate at report time with no date filter, so the same
    receipt printed in March and reprinted in June showed different amounts.
    """
    payment = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar_at_18,
        received_on=date(2026, 3, 15),
    )
    original = payment.amount

    ExchangeRate.objects.create(
        currency=zar_at_18, rate=Decimal("25"), effective_from=date(2026, 6, 1)
    )

    payment.refresh_from_db()
    assert payment.amount == original
    assert payment.exchange_rate.rate == Decimal("18")


def test_the_rate_used_is_the_one_in_force_on_the_receipt_date(
    learner, seeded, zar_at_18
):
    ExchangeRate.objects.create(
        currency=zar_at_18, rate=Decimal("25"), effective_from=date(2026, 6, 1)
    )
    march = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar_at_18,
        received_on=date(2026, 3, 15),
    )
    july = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar_at_18,
        received_on=date(2026, 7, 1),
    )
    assert march.amount == Decimal("100.0000")
    assert july.amount == Decimal("72.0000")


def test_a_payment_with_no_rate_on_that_date_is_refused(learner, seeded, zar_at_18):
    """
    Refused loudly. Legacy would have converted it to zero and carried on, so the
    learner's balance would not have moved and nobody would have been told why.
    """
    from apps.billing.services.invoicing_service import BillingError

    with pytest.raises(BillingError) as exc:
        payment_service.receive_payment(
            learner=learner,
            amount=Decimal("1800"),
            tender_currency=zar_at_18,
            received_on=date(2025, 6, 1),  # before the first rate
        )
    assert exc.value.code == "no_exchange_rate"
    assert not Payment.objects.filter(learner=learner).exists()


def test_a_foreign_payment_allocates_against_invoices_in_base_currency(
    learner, seeded, zar_at_18, invoice
):
    """
    Invoices are denominated in the base currency, so a foreign payment must
    allocate its *converted* value — not the tendered figure.
    """
    payment = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar_at_18,
        received_on=date(2026, 3, 15),
        allocations=[{"invoice": invoice.pk, "amount": Decimal("100")}],
    )
    invoice.refresh_from_db()
    assert payment.allocated == Decimal("100.0000")
    assert payment.unallocated == Decimal("0.0000")


def test_a_tender_currency_that_is_the_base_is_treated_as_base(
    learner, seeded, zar_at_18
):
    """Passing USD explicitly must behave exactly like passing nothing."""
    base = Currency.objects.get(is_base=True)
    payment = payment_service.receive_payment(
        learner=learner, amount=Decimal("100"), tender_currency=base
    )
    assert payment.amount == Decimal("100.0000")
    assert payment.tender_currency_id is None
    assert payment.exchange_rate_id is None


def test_an_amount_that_converts_below_a_hundredth_of_a_cent_is_refused(
    learner, seeded
):
    """
    A guard legacy had no equivalent of. With a hyper-inflated currency the
    tendered figure can round to zero in the base currency, and a zero payment
    would consume a receipt number while moving no balance.
    """
    from apps.billing.services.invoicing_service import BillingError

    Currency.objects.filter(is_base=True).exclude(code="USD").update(is_base=False)
    Currency.objects.update_or_create(
        code="USD", defaults={"name": "US Dollar", "symbol": "$", "is_base": True}
    )
    zwl, _ = Currency.objects.update_or_create(
        code="ZWL", defaults={"name": "Zim Dollar", "symbol": "Z$", "is_base": False}
    )
    ExchangeRate.objects.create(
        currency=zwl, rate=Decimal("100000000"), effective_from=date(2026, 1, 1)
    )

    with pytest.raises(BillingError) as exc:
        payment_service.receive_payment(
            learner=learner,
            amount=Decimal("1000"),  # -> 0.00001 USD, rounds to 0.0000
            tender_currency=zwl,
            received_on=date(2026, 3, 1),
        )
    assert exc.value.code == "amount_not_positive"


# ------------------------------------------------------------------ over API


def test_receive_a_foreign_payment_through_the_api(
    cashier_client, learner, seeded, zar_at_18, invoice
):
    from django.urls import reverse

    r = cashier_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.pk,
            "amount": "1800",
            "method": "cash",
            "received_on": "2026-03-15",
            "tender_currency": "ZAR",
            "allocations": [{"invoice": invoice.pk, "amount": "100"}],
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["tender_currency_code"] == "ZAR"
    assert r.data["tender_amount"] == "1800.0000"
    assert r.data["amount"] == "100.0000"
    assert r.data["rate_applied"] == "18.00000000"


def test_api_rejects_a_currency_with_no_rate(cashier_client, learner, seeded, zar_at_18):
    from django.urls import reverse

    r = cashier_client.post(
        reverse("v1:billing:payment-list"),
        {
            "learner": learner.pk,
            "amount": "1800",
            "received_on": "2025-06-01",
            "tender_currency": "ZAR",
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "no_exchange_rate"


def test_the_receipt_carries_both_figures_and_the_rate(
    cashier_client, learner, seeded, zar_at_18
):
    from django.urls import reverse

    payment = payment_service.receive_payment(
        learner=learner,
        amount=Decimal("1800"),
        tender_currency=zar_at_18,
        received_on=date(2026, 3, 15),
    )
    r = cashier_client.get(reverse("v1:billing:payment-receipt", args=[payment.pk]))
    assert r.status_code == 200
    assert r.data["tender_currency"] == "ZAR"
    assert r.data["tender_amount"] == "1800.0000"
    assert r.data["rate_applied"] == "18.00000000"
    assert r.data["amount"] == "100.0000"
