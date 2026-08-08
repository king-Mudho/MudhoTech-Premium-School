"""
Shared field types.

BR-FIN-001..004 / BR-PAY-001: the legacy system stored money in four mutually
incompatible types — int(11) for payroll (no cents at all), float for fees and
expenses, and varchar for the general ledger, journal, cash book, fixed assets,
invoices and POS. Every monetary value in this system uses MoneyField, which is
Decimal end-to-end. There is no other correct way to store money here.
"""

from decimal import Decimal

from django.db import models

MONEY_MAX_DIGITS = 18
MONEY_DECIMAL_PLACES = 4
ZERO = Decimal("0.0000")


class MoneyField(models.DecimalField):
    """NUMERIC(18, 4). Never float, never int, never varchar."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_digits", MONEY_MAX_DIGITS)
        kwargs.setdefault("decimal_places", MONEY_DECIMAL_PLACES)
        kwargs.setdefault("default", ZERO)
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        if kwargs.get("max_digits") == MONEY_MAX_DIGITS:
            del kwargs["max_digits"]
        if kwargs.get("decimal_places") == MONEY_DECIMAL_PLACES:
            del kwargs["decimal_places"]
        if kwargs.get("default") == ZERO:
            del kwargs["default"]
        return name, path, args, kwargs
