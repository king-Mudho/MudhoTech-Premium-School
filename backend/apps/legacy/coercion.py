"""
Turning legacy strings into values, and saying so when it cannot be done.

The legacy schema types almost nothing. `is_active` is `varchar(255)` on 38 of
159 tables, `updated_at` is `varchar` on 48, dates are `varchar(100)`, and money
is `float(10,2)` or a JSON blob in a `text` column. Every one of those needs a
decision, and the decisions belong in one place where they can be read and
tested rather than scattered through seven loaders.

The rule throughout: **never invent a value.** A field that cannot be coerced
returns the caller's default and raises an issue on the run, so the row is
migrated with a recorded gap rather than a plausible-looking guess.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone

#: What legacy wrote into `is_active varchar(255)` over four years of the
#: vendor's own churn. Everything here means "yes".
_TRUTHY = {"1", "yes", "y", "true", "t", "on", "active", "enabled"}

#: And "no". Note the empty string is in neither: `student_fees_deposite` has
#: `is_active = ''` on every row, which means the column was never populated at
#: all and cannot be read either way. See `legacy_bool`.
_FALSY = {"0", "no", "n", "false", "f", "off", "inactive", "disabled", "deleted"}

#: MySQL's zero date. `front_cms_pages.publish_date` and several `dob` columns
#: hold it because the column is `NOT NULL` with no default.
_ZERO_DATES = {"0000-00-00", "0000-00-00 00:00:00", "00/00/0000"}

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d-%b-%Y",
    "%d %B %Y",
)

_DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d-%m-%Y %H:%M:%S",
)


class Uncoercible(Exception):
    """The value is present but cannot be read as the type asked for."""

    def __init__(self, code: str, raw, detail: str = ""):
        self.code = code
        self.raw = raw
        self.detail = detail
        super().__init__(f"{code}: {raw!r} {detail}".strip())


def text(value, *, default: str = "", limit: int | None = None) -> str:
    """
    A trimmed string, with the legacy placeholders treated as absent.

    Legacy front ends wrote `'NA'`, `'N/A'`, `'na'` and `'-'` into required
    varchars rather than leaving them empty. Carrying those across would put the
    literal text "NA" on a parent's phone number in the new system.
    """
    if value is None:
        return default
    cleaned = str(value).strip()
    if cleaned.lower() in {"", "na", "n/a", "null", "none", "-", "--"}:
        return default
    if limit is not None and len(cleaned) > limit:
        cleaned = cleaned[:limit]
    return cleaned


def legacy_bool(value, *, default: bool) -> bool:
    """
    `is_active varchar(255)` read honestly.

    An empty string is **not** false — it means the column was never written.
    The caller supplies what absence should mean for that table, because it
    differs: an empty `students.is_active` means an active learner (the column
    is only set on deactivation), while an empty `contents.is_active` means the
    vendor's upload form never set it.
    """
    if value is None:
        return default
    raw = str(value).strip().lower()
    if raw == "":
        return default
    if raw in _TRUTHY:
        return True
    if raw in _FALSY:
        return False
    raise Uncoercible("unreadable_flag", value)


def legacy_date(value, *, default: date | None = None) -> date | None:
    """A date from any of the seven formats the legacy front ends wrote."""
    if value is None:
        return default
    raw = str(value).strip()
    if raw == "" or raw in _ZERO_DATES:
        return default
    if " " in raw:
        # A datetime in a date column; the time is noise.
        raw = raw.split(" ", 1)[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise Uncoercible("unreadable_date", value)


def legacy_datetime(value, *, default: datetime | None = None) -> datetime | None:
    """An aware datetime. `updated_at varchar` on 48 tables holds anything."""
    if value is None:
        return default
    raw = str(value).strip()
    if raw == "" or raw in _ZERO_DATES:
        return default
    for fmt in _DATETIME_FORMATS:
        try:
            parsed = datetime.strptime(raw, fmt)
            break
        except ValueError:
            continue
    else:
        as_date = legacy_date(raw, default=None)
        if as_date is None:
            raise Uncoercible("unreadable_datetime", value)
        parsed = datetime.combine(as_date, datetime.min.time())
    return timezone.make_aware(parsed, timezone.get_default_timezone())


def money(value, *, default: Decimal | None = None) -> Decimal:
    """
    A `Decimal` from a legacy `float(10,2)` or a numeric string.

    `float(10,2)` is why the new schema uses `NUMERIC(18,4)`: the legacy column
    cannot hold a cent exactly. Going through `str()` rather than
    `Decimal(float)` keeps the two decimal places the database actually stored
    instead of the binary approximation behind them.
    """
    if value is None or str(value).strip() == "":
        if default is None:
            raise Uncoercible("missing_amount", value)
        return default
    raw = str(value).strip().replace(",", "").replace("$", "")
    try:
        return Decimal(raw)
    except (InvalidOperation, ValueError):
        raise Uncoercible("unreadable_amount", value)


def integer(value, *, default: int | None = None) -> int | None:
    if value is None or str(value).strip() == "":
        return default
    try:
        return int(str(value).strip())
    except ValueError:
        raise Uncoercible("unreadable_integer", value)


def foreign_key(value) -> int | None:
    """
    A legacy foreign key, with `0` read as absent.

    Legacy has no foreign key constraints anywhere in 177 tables, and unset
    references are written as `0` rather than NULL — `students.school_house_id`,
    `route_id`, `hostel_room_id` are all `0` on most rows. `0` is never a real
    id here, because every table's `id` is `AUTO_INCREMENT` starting at 1.
    """
    parsed = integer(value, default=None)
    if parsed in (None, 0):
        return None
    return parsed


def payment_detail(value) -> list[dict]:
    """
    `student_fees_deposite.amount_detail` — the school's money, in a text column.

    The shape is a JSON object keyed by an arbitrary index, each entry holding
    one payment:

        {"1": {"amount": "80", "date": "2025-02-17", "amount_discount": "0",
               "amount_fine": "0", "description": "", "payment_mode": "ECOCASH USD",
               "invoice": "59", "inv_no": 1}}

    So **one row can hold several payments**, which is why the baseline's
    "127 payments" is a row count rather than a payment count. Returns the
    entries in key order, oldest first.
    """
    if value is None or str(value).strip() == "":
        return []
    try:
        parsed = json.loads(value)
    except (ValueError, TypeError):
        raise Uncoercible("unreadable_payment_detail", value)
    if not isinstance(parsed, dict):
        raise Uncoercible("unexpected_payment_detail", value, "not a JSON object")

    entries = []
    for key in sorted(parsed, key=_numeric_key):
        entry = parsed[key]
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _numeric_key(key):
    try:
        return (0, int(key))
    except (TypeError, ValueError):
        return (1, str(key))
