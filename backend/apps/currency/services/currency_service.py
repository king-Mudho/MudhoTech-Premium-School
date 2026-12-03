"""
Currency and exchange-rate business logic.

Every rule here traces to a defect found in `mks/`. See
`docs/TRACEABILITY.md`, module 8.
"""

from __future__ import annotations

from datetime import date as date_type
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.apps import apps
from django.db import connection, transaction
from django.db.models import Q

from apps.core.fields import MoneyField, ZERO
from apps.currency.models import ExchangeRate, RateSource
from apps.schoolsettings.models import Currency

#: Money is NUMERIC(18,4) everywhere in this system, so conversions round to 4dp.
#: Rates carry 8dp precisely so that this rounding happens once, at the end, and
#: not repeatedly through a chain of intermediate values.
MONEY_QUANTUM = Decimal("0.0001")


class CurrencyError(Exception):
    """Base class so callers can catch the whole family."""


class NoBaseCurrency(CurrencyError):
    """No currency is marked `is_base`. Nothing can be converted."""


class NoRateAvailable(CurrencyError):
    """
    No rate is in effect for that currency on that date.

    Legacy did `$row1_rate->home_rate` with no null check, so a missing rate
    produced null, the multiplication produced 0, and the money silently
    vanished from the report. This is an exception precisely so it cannot.
    """

    def __init__(self, currency_code, on_date):
        self.currency_code = currency_code
        self.on_date = on_date
        super().__init__(
            f"No exchange rate for {currency_code} in effect on {on_date}."
        )


class RateNotEditable(CurrencyError):
    """
    Rates are append-only.

    Legacy's edit screen updated `bank_rates` in place while `bank_rates_history`
    sat empty, so the previous rate was destroyed and no past report could ever
    be reproduced. Corrections here are new rows.
    """


def get_base_currency() -> Currency:
    base = Currency.objects.filter(is_base=True).first()
    if base is None:
        raise NoBaseCurrency(
            "No base currency is configured. Set one before using multi-currency."
        )
    return base


def rate_on(currency: Currency, on_date: date_type) -> Decimal:
    """
    The rate in effect for `currency` on `on_date` — units of `currency` per one
    unit of base.

    "In effect" means the most recent rate whose `effective_from` is on or before
    that date. Legacy never filtered by date at all: it ran
    `SELECT * FROM bank_rates WHERE foreign_currency = ?` and took `->row()` with
    no ORDER BY, so it got an arbitrary row and every historical report changed
    value the moment a new rate was entered.
    """
    if currency.is_base:
        return Decimal(1)

    rate = (
        ExchangeRate.objects.filter(currency=currency, effective_from__lte=on_date)
        .order_by("-effective_from")
        .values_list("rate", flat=True)
        .first()
    )
    if rate is None:
        raise NoRateAvailable(currency.code, on_date)
    return rate


def rate_row_on(currency: Currency, on_date: date_type) -> ExchangeRate | None:
    """
    The rate *row* in effect, so a transaction can pin the exact rate it used.

    Returns None for the base currency, which has no row by design.
    """
    if currency.is_base:
        return None
    row = (
        ExchangeRate.objects.filter(currency=currency, effective_from__lte=on_date)
        .order_by("-effective_from")
        .first()
    )
    if row is None:
        raise NoRateAvailable(currency.code, on_date)
    return row


def _quantize(amount: Decimal) -> Decimal:
    return amount.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def to_base(amount: Decimal, currency: Currency, on_date: date_type) -> Decimal:
    """Convert an amount in `currency` into the base currency."""
    if currency.is_base:
        return _quantize(amount)
    return _quantize(amount / rate_on(currency, on_date))


def from_base(amount: Decimal, currency: Currency, on_date: date_type) -> Decimal:
    """Convert a base-currency amount into `currency`."""
    if currency.is_base:
        return _quantize(amount)
    return _quantize(amount * rate_on(currency, on_date))


def convert(
    amount: Decimal,
    from_currency: Currency,
    to_currency: Currency,
    on_date: date_type,
) -> Decimal:
    """
    Convert between any two currencies, triangulating through the base.

    Because both legs read the same single rate per currency, a pair can never
    contradict its own inverse. Legacy stored `foreign_rate` and `home_rate` as
    two independently typed strings with nothing tying them together, and then
    used *different formulas* depending on which branch it took —
    `home_rate * amount` in one and `amount / foreign_rate` in the other — so a
    round trip did not return the original figure.

    Rounding happens once, at the end. Converting via an intermediate rounded
    value is what makes cross-rates drift.
    """
    if amount == ZERO:
        return ZERO
    if from_currency.pk == to_currency.pk:
        return _quantize(amount)

    in_base = (
        amount if from_currency.is_base else amount / rate_on(from_currency, on_date)
    )
    if to_currency.is_base:
        return _quantize(in_base)
    return _quantize(in_base * rate_on(to_currency, on_date))


@transaction.atomic
def register_rate(
    *,
    currency: Currency,
    rate: Decimal,
    effective_from: date_type,
    source: str = RateSource.MANUAL,
    note: str = "",
    user=None,
) -> ExchangeRate:
    """
    Record a rate. Append-only — the same currency and date is an update of that
    day's figure, any other date is a new row that leaves history intact.

    The base currency is rejected outright: its rate is 1 by definition. Legacy
    let a user type the home rate into a text box, and every report multiplied by
    whatever they typed.
    """
    if currency.is_base:
        raise CurrencyError(
            f"{currency.code} is the base currency; its rate is 1 by definition "
            "and cannot be set."
        )
    if not currency.is_active:
        raise CurrencyError(f"{currency.code} is not active.")
    if rate <= ZERO:
        raise CurrencyError("A rate must be greater than zero.")

    obj, _created = ExchangeRate.objects.update_or_create(
        currency=currency,
        effective_from=effective_from,
        defaults={
            "rate": rate,
            "source": source,
            "note": note,
            "updated_by": user,
        },
    )
    if obj.created_by_id is None and user is not None:
        obj.created_by = user
        obj.save(update_fields=["created_by", "updated_at"])
    return obj


@transaction.atomic
def set_base_currency(*, currency: Currency, user=None) -> Currency:
    """
    Move the base currency.

    A single partial unique index guarantees one base at most, so the old one has
    to be cleared in the same transaction. Legacy had no such guarantee: the home
    currency lived in its own table that the edit screen wrote to the *wrong*
    table entirely (`Homecurrencies_model::add()` updates `currency_table`), so
    editing the home currency silently did nothing to it.

    Rates and monetary values are denominated in the base currency. Changing it
    after they exist would silently reinterpret the school's financial history.
    """
    from apps.schoolsettings.models import School

    # Serialize competing base-currency changes and re-read the selected row.
    # PostgreSQL is required for the table locks used by this operation.
    if connection.vendor != "postgresql":
        raise CurrencyError("Changing the base currency requires PostgreSQL.")
    with connection.cursor() as cursor:
        cursor.execute(f"LOCK TABLE {connection.ops.quote_name(Currency._meta.db_table)} IN SHARE ROW EXCLUSIVE MODE")
    currency = Currency.objects.get(pk=currency.pk)
    if currency.is_base:
        school = School.load()
        if school.base_currency_id != currency.pk:
            school.base_currency = currency
            school.save(update_fields=["base_currency", "updated_at"])
        return currency
    if not currency.is_active:
        raise CurrencyError(f"{currency.code} is not active and cannot be the base.")

    # Prevent existing or in-flight monetary writes from racing the audit. The
    # metadata includes soft-deleted rows: historical amounts still matter.
    monetary_models = [model for model in apps.get_models() if model._meta.managed and
                       any(isinstance(field, MoneyField) for field in model._meta.local_concrete_fields)]
    tables = sorted({ExchangeRate._meta.db_table, *(model._meta.db_table for model in monetary_models)})
    with connection.cursor() as cursor:
        names = ", ".join(connection.ops.quote_name(table) for table in tables)
        cursor.execute(f"LOCK TABLE {names} IN SHARE ROW EXCLUSIVE MODE")
    if ExchangeRate.objects.exists():
        raise CurrencyError(
            "Exchange rates already exist and are quoted against the current base "
            "currency. Changing the base would silently reinterpret every one of "
            "them. Remove or re-quote the rates first."
        )

    for model in monetary_models:
        money_fields = [field for field in model._meta.local_concrete_fields if isinstance(field, MoneyField)]
        nonzero = Q()
        for field in money_fields:
            nonzero |= Q(**{f"{field.name}__isnull": False}) & ~Q(**{field.name: ZERO})
        if model._base_manager.filter(nonzero).exists():
            raise CurrencyError(
                "Monetary records already exist. Changing the base currency would "
                "reinterpret them; use a controlled accounting migration instead."
            )

    Currency.objects.filter(is_base=True).update(is_base=False)
    currency.is_base = True
    currency.save(update_fields=["is_base"])
    school = School.load()
    school.base_currency = currency
    school.save(update_fields=["base_currency", "updated_at"])
    return currency


def parse_legacy_rate(raw: str) -> Decimal | None:
    """
    Parse a rate out of a legacy `varchar(50)` column.

    Used by the OQ-4 data-migration workstream, and deliberately conservative:
    it returns None rather than guessing, so the importer can reject the row and
    report it instead of writing a wrong number into the ledger. Thousands
    separators are the trap — PHP's `(float)"1,250"` is 1.0, which would have
    understated a rate by three orders of magnitude.
    """
    if raw is None:
        return None
    text = str(raw).strip().replace(" ", "")
    if not text:
        return None
    if "," in text and "." in text:
        # Both present: whichever comes last is the decimal separator.
        text = (
            text.replace(",", "")
            if text.rfind(".") > text.rfind(",")
            else text.replace(".", "").replace(",", ".")
        )
    elif "," in text:
        parts = text.split(",")
        # "1,5" is a decimal comma; "1,250" and "1,250,000" are separators.
        text = (
            text.replace(",", ".")
            if len(parts) == 2 and len(parts[1]) != 3
            else text.replace(",", "")
        )
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return value if value > ZERO else None
