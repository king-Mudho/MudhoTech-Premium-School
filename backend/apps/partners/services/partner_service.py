"""
Maintaining the customer and supplier register.

Legacy kept two tables with identical columns, so a party that both bought from
and sold to the school existed twice with nothing linking the records — and its
statement was therefore split in half.

BR-PTR-020  A partner code is unique and allocated from a sequence.
BR-PTR-021  One party, one record, whichever direction it trades in.
BR-PTR-022  A partner with history is deactivated, never deleted.
"""

from __future__ import annotations

from django.db import transaction

from apps.partners.models import Partner
from apps.partners.services.invoicing_service import PartnerError
from apps.schoolsettings.services import numbering_service


@transaction.atomic
def create_partner(
    *, name, is_customer=False, is_supplier=False, code=None, user=None, **extra
) -> Partner:
    if not is_customer and not is_supplier:
        raise PartnerError(
            "no_role",
            "A partner must be a customer, a supplier, or both.",
        )
    return Partner.objects.create(
        code=code or numbering_service.allocate("partner_code"),
        name=name,
        is_customer=is_customer,
        is_supplier=is_supplier,
        created_by=user,
        updated_by=user,
        **extra,
    )


@transaction.atomic
def deactivate(*, partner, user=None) -> Partner:
    """
    BR-PTR-022. A partner carrying invoices is never deleted — the invoices
    would go with it, and the ledger would be left overstated.
    """
    partner.is_active = False
    partner.updated_by = user
    partner.save(update_fields=["is_active", "updated_by", "updated_at"])
    return partner


def can_delete(partner) -> bool:
    return not partner.invoices.exists() and not partner.settlements.exists()
