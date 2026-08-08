"""
Document number allocation.

BR-BIL-002 (Deprecate): the legacy receipt number was
`"REC" + sprintf('%04s', COUNT(*) + 1)` — derived from a row count, not a
monotonic counter. Deleting any deposit row caused the next receipt to collide
with an existing one, and two concurrent payments could allocate the same value.

`allocate()` takes a row lock, so concurrent callers serialise and every number
is issued exactly once. Callers must still enforce a unique constraint on the
stored document number as a second line of defence.
"""

from django.db import transaction

from apps.schoolsettings.models import NumberSequence


class UnknownSequence(Exception):
    pass


@transaction.atomic
def allocate(key):
    """Consume and return the next number for `key`, e.g. 'REC000042'."""
    try:
        sequence = NumberSequence.objects.select_for_update().get(key=key)
    except NumberSequence.DoesNotExist as exc:
        raise UnknownSequence(f"No number sequence configured for '{key}'.") from exc

    value = sequence.next_value
    sequence.next_value = value + 1
    sequence.save(update_fields=["next_value", "updated_at"])
    return f"{sequence.prefix}{str(value).zfill(sequence.padding)}"
