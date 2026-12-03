"""Unit tests for the currency service — one per business rule."""

from datetime import date
from decimal import Decimal

import pytest

from apps.currency.models import ExchangeRate
from apps.currency.services import currency_service
from apps.schoolsettings.models import Currency

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------- rate lookup


def test_base_currency_rate_is_always_one(usd):
    """BR-CUR-001. It is a property of being the base, not a stored number."""
    assert currency_service.rate_on(usd, date(2026, 6, 1)) == Decimal(1)


def test_rate_in_force_is_the_most_recent_on_or_before_the_date(zar):
    """BR-CUR-002."""
    ExchangeRate.objects.create(currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1))
    ExchangeRate.objects.create(currency=zar, rate=Decimal("19"), effective_from=date(2026, 3, 1))
    ExchangeRate.objects.create(currency=zar, rate=Decimal("20"), effective_from=date(2026, 6, 1))

    assert currency_service.rate_on(zar, date(2026, 2, 15)) == Decimal("18")
    assert currency_service.rate_on(zar, date(2026, 3, 1)) == Decimal("19")
    assert currency_service.rate_on(zar, date(2026, 5, 31)) == Decimal("19")
    assert currency_service.rate_on(zar, date(2026, 12, 31)) == Decimal("20")


def test_a_date_before_the_first_rate_raises(zar, zar_rate):
    """
    BR-CUR-003. Legacy returned null and multiplied by it, producing 0 — money
    disappeared from the report with no error anywhere.
    """
    with pytest.raises(currency_service.NoRateAvailable):
        currency_service.rate_on(zar, date(2025, 12, 31))


def test_missing_base_currency_is_an_explicit_error(db):
    Currency.objects.filter(is_base=True).update(is_base=False)
    with pytest.raises(currency_service.NoBaseCurrency):
        currency_service.get_base_currency()


# -------------------------------------------------------------- conversion


def test_foreign_to_base(zar, zar_rate):
    """180 ZAR at 18 to the dollar is 10 USD."""
    base = Currency.objects.get(is_base=True)
    assert currency_service.convert(
        Decimal("180"), zar, base, date(2026, 6, 1)
    ) == Decimal("10.0000")


def test_base_to_foreign(usd, zar, zar_rate):
    assert currency_service.convert(
        Decimal("10"), usd, zar, date(2026, 6, 1)
    ) == Decimal("180.0000")


def test_cross_rate_triangulates_through_the_base(zar, zar_rate, zwl, zwl_rate):
    """
    BR-CUR-004. 1800 ZAR -> 100 USD -> 200,000 ZWL.

    Legacy could not do this at all: it only ever compared one currency against
    the home currency, using a different formula on each branch.
    """
    assert currency_service.convert(
        Decimal("1800"), zar, zwl, date(2026, 6, 1)
    ) == Decimal("200000.0000")


def test_conversion_round_trips(zar, zar_rate):
    """
    BR-CUR-005 — the reciprocity guarantee.

    Legacy stored `foreign_rate` and `home_rate` as two separately typed strings
    with nothing tying them together, so this did not hold.
    """
    base = Currency.objects.get(is_base=True)
    original = Decimal("1234.5600")
    there = currency_service.convert(original, base, zar, date(2026, 6, 1))
    back = currency_service.convert(there, zar, base, date(2026, 6, 1))
    assert back == original


def test_same_currency_conversion_is_identity(zar, zar_rate):
    assert currency_service.convert(
        Decimal("99.9999"), zar, zar, date(2026, 6, 1)
    ) == Decimal("99.9999")


def test_zero_converts_to_zero_without_needing_a_rate(zar):
    base = Currency.objects.get(is_base=True)
    assert currency_service.convert(Decimal("0"), zar, base, date(2026, 6, 1)) == Decimal("0")


def test_conversion_rounds_half_up_to_four_places(zwl, zwl_rate):
    """
    BR-CUR-006. One ZWL at 2000 to the dollar is 0.0005 USD, which must round
    up rather than truncate to zero.
    """
    base = Currency.objects.get(is_base=True)
    assert currency_service.convert(
        Decimal("1"), zwl, base, date(2026, 6, 1)
    ) == Decimal("0.0005")


# ----------------------------------------------------------- registering rates


def test_register_rate_creates_a_row(zar):
    rate = currency_service.register_rate(
        currency=zar, rate=Decimal("18.5"), effective_from=date(2026, 2, 1)
    )
    assert rate.pk and rate.rate == Decimal("18.5")


def test_registering_the_same_day_twice_updates_that_day_only(zar, zar_rate):
    """Correcting today's figure must not destroy yesterday's."""
    currency_service.register_rate(
        currency=zar, rate=Decimal("19"), effective_from=date(2026, 3, 1)
    )
    currency_service.register_rate(
        currency=zar, rate=Decimal("19.5"), effective_from=date(2026, 3, 1)
    )
    assert ExchangeRate.objects.filter(currency=zar).count() == 2
    assert currency_service.rate_on(zar, date(2026, 2, 1)) == Decimal("18")
    assert currency_service.rate_on(zar, date(2026, 3, 1)) == Decimal("19.5")


def test_a_rate_cannot_be_set_for_the_base_currency(usd):
    """BR-CUR-001. Legacy let a user type this into `home_rate`."""
    with pytest.raises(currency_service.CurrencyError):
        currency_service.register_rate(
            currency=usd, rate=Decimal("2000"), effective_from=date(2026, 1, 1)
        )


def test_a_non_positive_rate_is_rejected(zar):
    with pytest.raises(currency_service.CurrencyError):
        currency_service.register_rate(
            currency=zar, rate=Decimal("0"), effective_from=date(2026, 1, 1)
        )


def test_an_inactive_currency_cannot_take_a_rate(zar):
    zar.is_active = False
    zar.save()
    with pytest.raises(currency_service.CurrencyError):
        currency_service.register_rate(
            currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1)
        )


# ---------------------------------------------------------- base currency move


def test_base_currency_can_move_while_no_rates_exist(usd, zar):
    from apps.schoolsettings.models import School

    currency_service.set_base_currency(currency=zar)
    zar.refresh_from_db()
    usd.refresh_from_db()
    assert zar.is_base and not usd.is_base
    assert School.load().base_currency_id == zar.pk


def test_base_currency_cannot_move_once_rates_exist(usd, zar, zar_rate):
    """
    Every rate is quoted against the base, so moving it would silently
    reinterpret all of them.
    """
    with pytest.raises(currency_service.CurrencyError):
        currency_service.set_base_currency(currency=zar)


def test_base_currency_cannot_move_after_money_is_recorded(usd, zar, learner):
    from apps.billing.services.payment_service import receive_payment

    payment = receive_payment(learner=learner, amount=Decimal("25.00"))
    payment.delete()  # Historical amounts still matter when soft-deleted.
    with pytest.raises(currency_service.CurrencyError, match="Monetary records already exist"):
        currency_service.set_base_currency(currency=zar)
    usd.refresh_from_db()
    zar.refresh_from_db()
    assert usd.is_base and not zar.is_base


def test_only_one_currency_is_ever_the_base(usd, zar):
    currency_service.set_base_currency(currency=zar)
    assert Currency.objects.filter(is_base=True).count() == 1


# -------------------------------------------------- legacy varchar rate parsing


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2000", Decimal("2000")),
        (" 18 ", Decimal("18")),
        ("18.50", Decimal("18.50")),
        ("1,250", Decimal("1250")),      # thousands separator
        ("1,250,000", Decimal("1250000")),
        ("1,5", Decimal("1.5")),         # decimal comma
        ("1.250,75", Decimal("1250.75")),  # European
        ("1,250.75", Decimal("1250.75")),  # Anglo
    ],
)
def test_legacy_rate_strings_that_parse(raw, expected):
    assert currency_service.parse_legacy_rate(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", None, "abc", "n/a", "0", "-5", "18 ZAR"])
def test_legacy_rate_strings_that_must_be_rejected_not_guessed(raw):
    """
    OQ-4. Returning None makes the importer reject and report the row. PHP's
    `(float)"abc"` is 0.0 and `(float)"1,250"` is 1.0 — both would have written a
    wrong number into the ledger without complaint.
    """
    assert currency_service.parse_legacy_rate(raw) is None
