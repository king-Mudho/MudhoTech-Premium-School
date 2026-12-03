"""Paynow/base-currency guard for use inside a database transaction."""
from django.db import connection

from apps.schoolsettings.models import Currency, School


def lock_matching_base_currency(currency_code):
    """Serialize against base-currency changes, then check the saved currency.

    Paynow's status message does not attest a currency, so the merchant must
    configure and verify the integration's currency separately before use.
    """
    if not connection.in_atomic_block or connection.vendor != "postgresql":
        raise ValueError("Payment currency checks require a PostgreSQL transaction")
    if not isinstance(currency_code, str) or len(currency_code) != 3 or not currency_code.isascii() or not currency_code.isupper() or not currency_code.isalpha():
        raise ValueError("The Paynow merchant currency must be configured")
    with connection.cursor() as cursor:
        table = connection.ops.quote_name(Currency._meta.db_table)
        cursor.execute(f"LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE")
    base = Currency.objects.filter(is_base=True, is_active=True).first()
    if base is None or base.code != currency_code:
        raise ValueError("The Paynow merchant currency must match the school's base currency")
    if not School.objects.filter(pk=1, base_currency=base).exists():
        raise ValueError("The school currency setting does not match the active base currency")
    return base
