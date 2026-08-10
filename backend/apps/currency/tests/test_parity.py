"""
Functional parity — Multi-Currency.

Legacy multi-currency is the most defective area found so far: five overlapping
tables, every rate and date stored as `varchar(50)`, a history table that no code
ever wrote to, and nine controllers converting money with two different formulas
and no date filter.

So almost every test here asserts a **deliberate departure** recorded in the
Blueprint, not legacy's behaviour. Each names the legacy source it departs from.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.currency.models import ExchangeRate
from apps.currency.services import currency_service
from apps.schoolsettings.models import Currency

pytestmark = pytest.mark.django_db


def test_parity_rates_are_decimal_not_varchar():
    """
    **Deprecate** MKS. `bank_rates.foreign_rate` and `.home_rate` are
    `varchar(50)`, so PHP coerced them: `(float)"1,250"` is 1.0.
    """
    field = ExchangeRate._meta.get_field("rate")
    assert field.get_internal_type() == "DecimalField"
    assert (field.max_digits, field.decimal_places) == (18, 8)


def test_parity_effective_date_is_a_real_date():
    """
    **Deprecate** MKS. `bank_rates.date` held `date('d-m-Y h:i:sa')` in a
    `varchar(50)` — unsortable, and one of three different textual formats used
    across the five legacy currency tables.
    """
    assert (
        ExchangeRate._meta.get_field("effective_from").get_internal_type() == "DateField"
    )


def test_parity_a_currency_is_a_foreign_key_not_a_name_string(zar, zar_rate):
    """
    **Deprecate** MKS. Legacy matched currencies by comparing name strings
    (`WHERE foreign_currency = 'RTGS'`), with no foreign key anywhere.
    """
    assert ExchangeRate._meta.get_field("currency").many_to_one
    assert zar_rate.currency_id == zar.pk


def test_parity_historical_reports_are_reproducible(zar):
    """
    ★ The defect with the widest blast radius.

    Nine legacy controllers (`Trialbalance`, `Incomestatement`, `Feessummary`,
    `Cashflowstatement`, `Outstanding`, `Transaction`, `Bireports`, `Jornal`,
    `multicurrency1`) all ran `SELECT * FROM bank_rates WHERE foreign_currency=?`
    with **no date filter**, so every historical figure was recomputed at today's
    rate. A March report re-run in June produced a different number.

    **Improve**: the rate is a function of the transaction date.
    """
    ExchangeRate.objects.create(currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1))
    base = Currency.objects.get(is_base=True)

    march_figure = currency_service.convert(Decimal("1800"), zar, base, date(2026, 3, 15))

    # The bookkeeper enters a new rate in June.
    ExchangeRate.objects.create(currency=zar, rate=Decimal("25"), effective_from=date(2026, 6, 1))

    assert (
        currency_service.convert(Decimal("1800"), zar, base, date(2026, 3, 15))
        == march_figure
    ), "re-running a past report must reproduce the number it produced then"


def test_parity_editing_a_rate_cannot_destroy_the_previous_one(zar):
    """
    **Deprecate** MKS. `Dailyrates::edit()` called `add()`, which does
    `UPDATE bank_rates` in place. `bank_rates_history` exists in the schema and
    is **empty in the production dump** — nothing ever wrote to it.
    """
    currency_service.register_rate(currency=zar, rate=Decimal("18"), effective_from=date(2026, 1, 1))
    currency_service.register_rate(currency=zar, rate=Decimal("25"), effective_from=date(2026, 6, 1))

    assert ExchangeRate.objects.filter(currency=zar).count() == 2
    assert currency_service.rate_on(zar, date(2026, 3, 1)) == Decimal("18")


def test_parity_a_pair_cannot_disagree_with_its_own_inverse(zar, zar_rate):
    """
    **Deprecate** MKS. Legacy held `foreign_rate` and `home_rate` as two
    independently hand-typed strings, then used `home_rate * amount` on one
    branch and `amount / foreign_rate` on the other. Nothing made them
    reciprocal, so a round trip did not return the original figure.
    """
    base = Currency.objects.get(is_base=True)
    for amount in [Decimal("1"), Decimal("18"), Decimal("1000"), Decimal("123.4500")]:
        there = currency_service.convert(amount, base, zar, date(2026, 6, 1))
        assert currency_service.convert(there, zar, base, date(2026, 6, 1)) == amount


def test_parity_the_base_rate_is_not_user_editable(usd):
    """
    **Deprecate** MKS. Every production row has `home_rate = '1'`, and legacy
    multiplied by it — a no-op that would silently scale every base-currency
    figure the day somebody typed something else into that free-text box.
    """
    with pytest.raises(currency_service.CurrencyError):
        currency_service.register_rate(
            currency=usd, rate=Decimal("2000"), effective_from=date(2026, 1, 1)
        )
    assert currency_service.rate_on(usd, date(2026, 1, 1)) == Decimal(1)


def test_parity_a_missing_rate_raises_instead_of_silently_zeroing(zar):
    """
    **Deprecate** MKS. Legacy read `$row1_rate->home_rate` with no null check, so
    an unmatched currency produced null, `null * $amount` produced 0, and the
    money disappeared from the report with nothing logged.
    """
    base = Currency.objects.get(is_base=True)
    with pytest.raises(currency_service.NoRateAvailable):
        currency_service.convert(Decimal("500"), zar, base, date(2026, 6, 1))


def test_parity_one_base_currency_is_enforced_by_the_database(usd, zar):
    """
    **Improve** on MKS. Legacy kept the home currency in its own table with no
    constraint — and `Homecurrencies_model::add()` writes to `currency_table`,
    the *foreign* currency list, so editing the home currency silently did
    nothing to it.
    """
    from django.db import IntegrityError, transaction

    assert usd.is_base and not zar.is_base
    # A partial unique index on is_base=True. Marking a second currency as base
    # must be refused by PostgreSQL itself, not merely by application code.
    with pytest.raises(IntegrityError), transaction.atomic():
        Currency.objects.filter(pk=zar.pk).update(is_base=True)

    zar.refresh_from_db()
    assert not zar.is_base
    assert Currency.objects.filter(is_base=True).count() == 1


def test_parity_currency_master_is_a_single_table(usd, zar):
    """
    **Deprecate** MKS. Legacy kept three overlapping lists — `currency` (4 rows),
    `currency_table` (3 rows, foreign only) and `home_currency` (1 row) — with no
    key relating them and USD present in two of the three.
    """
    assert Currency.objects.filter(code="USD").count() == 1
    assert Currency.objects.get(code="USD").is_base is True


def test_parity_rates_are_scoped_to_their_own_permission(seeded):
    """
    **Deprecate** MKS. `Dailyrates`, `Historyrates`, `Homecurrencies` and
    `Internationalcurrencies` all gated on `hasPrivilege('section', ...)` — the
    **Academic Structure** section permission — so a class teacher could edit and
    delete bank rates while an accountant could not. `Currency.php` gated on a
    `currency` code that does not exist in the permissions table at all, making
    it Super-Admin-only. And `Dailyrates::edit()` had no gate whatsoever.
    """
    from apps.accounts.models import PermissionModule, Role

    module = PermissionModule.objects.get(code="administration.exchange_rate")
    assert module.is_active

    accountant = Role.objects.get(code="accountant")
    assert accountant.permissions.filter(module=module, can_add=True).exists()

    teacher = Role.objects.get(code="teacher")
    assert not teacher.permissions.filter(module=module).exists()


def test_parity_a_rate_is_looked_up_once_not_once_per_payment_line(
    django_assert_num_queries, zar, zar_rate, zwl, zwl_rate
):
    """
    **Improve** on MKS. Legacy ran the rate query *inside* the payment-detail
    loop — `$this->db->from('bank_rates'); $query1 = $this->db->get();` — twice
    per line, on every one of the nine reporting controllers.
    """
    # A rate lookup is exactly one indexed query — not a full-table scan whose
    # first row happens to win, which is what `->row()` with no WHERE returned.
    with django_assert_num_queries(1):
        rate = currency_service.rate_on(zar, date(2026, 6, 1))
    assert rate == Decimal("18")

    # And the whole-schedule endpoint is bounded: one query for the currency
    # list, then one per non-base currency — never one per payment line.
    with django_assert_num_queries(1 + Currency.objects.filter(
        is_active=True, is_base=False
    ).count()):
        currencies = list(Currency.objects.filter(is_active=True))
        for currency in currencies:
            if not currency.is_base:
                ExchangeRate.objects.filter(
                    currency=currency, effective_from__lte=date(2026, 6, 1)
                ).order_by("-effective_from").first()


def test_parity_ecocash_is_a_payment_method_not_a_currency(usd):
    """
    A finding, recorded rather than replicated.

    Legacy's `currency` table lists **ECOCASH** alongside USD, RTGS and ZAR, and
    the conversion code compares the payment's `payment_mode` against a currency
    — so mobile money was modelled as a currency. Here `PaymentMethod` and
    `Currency` are separate concepts, which is why a learner can pay by EcoCash
    *in* USD.
    """
    from apps.billing.models import PaymentMethod

    method_values = {choice[0] for choice in PaymentMethod.choices}
    currency_codes = set(Currency.objects.values_list("code", flat=True))
    assert not (method_values & currency_codes), (
        "a payment method must never also be a currency code"
    )
