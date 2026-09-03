"""
Reading legacy values.

The rule under test throughout: **never invent a value**. Something unreadable
returns the caller's default and raises `Uncoercible` so the run can record it —
it never quietly becomes a plausible-looking figure.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.legacy import coercion


# ------------------------------------------------------------------- strings


@pytest.mark.parametrize("raw", ["", "  ", "NA", "n/a", "-", "--", "NULL", "none"])
def test_legacy_placeholders_read_as_absent(raw):
    """
    Legacy front ends wrote these into required varchars rather than leaving
    them empty. Carrying them across puts the literal text "NA" on a parent's
    phone number.
    """
    assert coercion.text(raw) == ""


def test_text_trims_and_truncates():
    assert coercion.text("  Form 1  ") == "Form 1"
    assert coercion.text("abcdef", limit=3) == "abc"


# --------------------------------------------------------------------- flags


@pytest.mark.parametrize("raw", ["1", "yes", "Y", "true", "on", "ACTIVE"])
def test_truthy_flags(raw):
    assert coercion.legacy_bool(raw, default=False) is True


@pytest.mark.parametrize("raw", ["0", "no", "false", "off", "disabled"])
def test_falsy_flags(raw):
    assert coercion.legacy_bool(raw, default=True) is False


def test_an_empty_flag_takes_the_callers_default():
    """
    An empty `is_active varchar(255)` means the column was never written, not
    that the row is inactive — and what absence means differs per table, so the
    caller decides.
    """
    assert coercion.legacy_bool("", default=True) is True
    assert coercion.legacy_bool("", default=False) is False


def test_an_unreadable_flag_is_refused_not_guessed():
    with pytest.raises(coercion.Uncoercible) as exc:
        coercion.legacy_bool("maybe", default=True)
    assert exc.value.code == "unreadable_flag"


# --------------------------------------------------------------------- dates


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2025-02-17", date(2025, 2, 17)),
        ("17-02-2025", date(2025, 2, 17)),
        ("17/02/2025", date(2025, 2, 17)),
        ("2025-02-17 08:28:52", date(2025, 2, 17)),
    ],
)
def test_dates_in_the_formats_legacy_wrote(raw, expected):
    assert coercion.legacy_date(raw) == expected


@pytest.mark.parametrize("raw", ["0000-00-00", "0000-00-00 00:00:00", ""])
def test_mysql_zero_dates_are_absent(raw):
    """
    `front_cms_pages.publish_date` and several `dob` columns hold the zero date
    because the column is NOT NULL with no default.
    """
    assert coercion.legacy_date(raw) is None


def test_an_unreadable_date_is_refused():
    with pytest.raises(coercion.Uncoercible) as exc:
        coercion.legacy_date("sometime in March")
    assert exc.value.code == "unreadable_date"


# --------------------------------------------------------------------- money


def test_money_keeps_the_stored_decimal_places():
    """
    Legacy stores money as `float(10,2)`. Going through `str()` keeps the two
    places the database held instead of the binary approximation behind them.
    """
    assert coercion.money("80.00") == Decimal("80.00")
    assert coercion.money("1,250.50") == Decimal("1250.50")
    assert coercion.money("$430") == Decimal("430")


def test_a_missing_amount_without_a_default_is_refused():
    with pytest.raises(coercion.Uncoercible) as exc:
        coercion.money("")
    assert exc.value.code == "missing_amount"
    assert coercion.money("", default=Decimal("0")) == Decimal("0")


def test_an_unreadable_amount_is_refused():
    with pytest.raises(coercion.Uncoercible):
        coercion.money("four hundred")


# ------------------------------------------------------------- foreign keys


def test_zero_is_an_absent_foreign_key():
    """
    Legacy has no foreign key constraints in 177 tables and writes unset
    references as `0`. Every `id` is AUTO_INCREMENT from 1, so `0` is never real.
    """
    assert coercion.foreign_key("0") is None
    assert coercion.foreign_key("") is None
    assert coercion.foreign_key(None) is None
    assert coercion.foreign_key("42") == 42


# ------------------------------------------------------------ payment detail


def test_payment_detail_yields_every_entry_in_key_order():
    """
    One `student_fees_deposite` row can hold several payments, which is why the
    baseline's "127 deposits" is a row count and not a payment count.
    """
    raw = (
        '{"2":{"amount":"100","date":"2025-03-01"},'
        ' "1":{"amount":"80","date":"2025-02-17"}}'
    )
    entries = coercion.payment_detail(raw)
    assert [e["amount"] for e in entries] == ["80", "100"]


def test_payment_detail_is_empty_when_the_column_is():
    assert coercion.payment_detail("") == []
    assert coercion.payment_detail(None) == []


def test_unparseable_payment_detail_is_refused_never_guessed():
    """Money in a text column. If it cannot be read, nobody may assume a figure."""
    with pytest.raises(coercion.Uncoercible) as exc:
        coercion.payment_detail("{not json")
    assert exc.value.code == "unreadable_payment_detail"
