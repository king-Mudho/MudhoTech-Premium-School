"""
Multi-currency — exchange rates.

The `Currency` master itself lives in `schoolsettings` (Foundation). This module
adds the thing legacy got wrong: **rates over time**.

Legacy spread this across five overlapping tables (`currency`, `currency_table`,
`home_currency`, `bank_rates`, `bank_rates_history`) and stored every rate and
date as `varchar(50)`. Two independently hand-typed rates per pair
(`foreign_rate` and `home_rate`) meant nothing enforced that they were
reciprocals; `bank_rates_history` was created and never written to, so editing a
rate destroyed the old one; and no report ever filtered rates by date, so a
January payment was converted at today's rate and every historical figure moved
whenever someone entered a new rate.

The model here fixes all of that structurally:

* One rate per currency, quoted **against the base currency** — cross-rates are
  triangulated, so a pair can never disagree with its own inverse.
* `Decimal(18, 8)`, never text.
* Rates are **append-only and immutable**. A correction is a new row with a new
  `effective_from`, so any report can be re-run for a past date and produce the
  same number it produced then.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import AuditedModel


class RateSource(models.TextChoices):
    """Where a rate came from. Legacy recorded only a free-text description."""

    MANUAL = "manual", "Entered manually"
    BANK = "bank", "Bank / interbank"
    OFFICIAL = "official", "Official / central bank"
    IMPORTED = "imported", "Imported from legacy MKS"


class ExchangeRate(AuditedModel):
    """
    How many units of `currency` equal **one unit of the base currency**, from
    `effective_from` until the next rate for the same currency.

    Legacy's live data quoted rates exactly this way — `foreign_currency='RTGS',
    home_currency='USD', foreign_rate='2000'` means 2000 RTGS to 1 USD — so the
    direction is preserved. What changes is that `home_rate` is gone: it was a
    free-text field that happened to contain '1' in every row, and multiplying by
    it was a no-op that would silently corrupt every base-currency figure the day
    somebody typed 2000 into it.

    The base currency has no row here. Its rate is 1 by definition, which is a
    property of being the base, not a number a user can mistype.
    """

    currency = models.ForeignKey(
        "schoolsettings.Currency", on_delete=models.PROTECT, related_name="rates"
    )
    #: Units of `currency` per 1 unit of base. 8 dp, because thinly-traded pairs
    #: need the precision and a rate is not money.
    rate = models.DecimalField(
        max_digits=18,
        decimal_places=8,
        validators=[MinValueValidator(Decimal("0.00000001"))],
    )
    #: A real date, not a `varchar(50)` holding `d-m-Y h:i:sa`. Legacy used three
    #: different textual date formats across its five currency tables, none of
    #: them sortable.
    effective_from = models.DateField(db_index=True)
    source = models.CharField(
        max_length=16, choices=RateSource.choices, default=RateSource.MANUAL
    )
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("currency__code", "-effective_from")
        constraints = [
            models.UniqueConstraint(
                fields=("currency", "effective_from"), name="uniq_rate_per_currency_day"
            ),
            models.CheckConstraint(condition=models.Q(rate__gt=0), name="rate_positive"),
        ]
        indexes = [
            models.Index(
                fields=("currency", "-effective_from"), name="idx_rate_lookup"
            ),
        ]

    def __str__(self):
        return f"{self.currency_id} @ {self.rate} from {self.effective_from}"
