"""
The dump parser.

Every case here is a shape that actually appears in the MKS dumps, not an
invented edge case. A parser bug is the worst kind of migration bug: it loses
rows silently and every downstream count looks plausible.
"""

import pytest

from apps.legacy import sqldump


def test_reads_a_plain_insert():
    sql = "INSERT INTO `classes` (`id`, `class`) VALUES (1, 'Form 1'),(2, 'Form 2');"
    assert list(sqldump.rows(sql, "classes")) == [
        {"id": "1", "class": "Form 1"},
        {"id": "2", "class": "Form 2"},
    ]


def test_whitespace_before_a_quote_is_separator_not_data():
    """
    `sessions.session` arrived as " 2025" before this was fixed, so the same
    year written with and without a leading space became two academic years.
    """
    sql = "INSERT INTO `sessions` (`id`, `session`) VALUES (26, ' 2025');"
    assert list(sqldump.rows(sql, "sessions")) == [{"id": "26", "session": " 2025"}]
    # The value keeps its own leading space; only the separator's is dropped.
    sql = "INSERT INTO `sessions` (`id`, `session`) VALUES (26,   '2025');"
    assert list(sqldump.rows(sql, "sessions")) == [{"id": "26", "session": "2025"}]


def test_null_is_distinguishable_from_the_string_null():
    sql = "INSERT INTO `t` (`a`, `b`) VALUES (NULL, 'NULL');"
    row = next(iter(sqldump.rows(sql, "t")))
    assert row["a"] is None
    assert row["b"] == "NULL"


def test_a_value_containing_the_row_separator_does_not_split_the_row():
    """Legacy content columns hold raw HTML. `),(` inside one is not a boundary."""
    sql = (
        "INSERT INTO `contents` (`id`, `body`) VALUES "
        "(1, '<a href=\"x\">one),(two</a>'),(2, 'plain');"
    )
    rows = list(sqldump.rows(sql, "contents"))
    assert len(rows) == 2
    assert rows[0]["body"] == '<a href="x">one),(two</a>'


def test_a_semicolon_inside_a_value_does_not_end_the_statement():
    """
    `amount_detail` holds JSON, and legacy descriptions hold HTML entities.
    Scanning for the next `;` truncates the INSERT and loses every later row —
    payments, in that table.
    """
    sql = (
        "INSERT INTO `student_fees_deposite` (`id`, `amount_detail`) VALUES "
        "(1, '{\"1\":{\"description\":\"paid &amp; cleared; thanks\"}}'),"
        "(2, '{\"1\":{\"amount\":\"80\"}}');"
    )
    rows = list(sqldump.rows(sql, "student_fees_deposite"))
    assert len(rows) == 2
    assert rows[1]["amount_detail"] == '{"1":{"amount":"80"}}'


def test_escaped_quotes_in_both_mysql_styles():
    sql = (
        "INSERT INTO `t` (`a`) VALUES "
        "('O\\'Brien'),"      # backslash escape
        "('D''Angelo');"      # doubled quote
    )
    assert [r["a"] for r in sqldump.rows(sql, "t")] == ["O'Brien", "D'Angelo"]


def test_escape_sequences_are_decoded():
    sql = "INSERT INTO `t` (`a`) VALUES ('line\\none\\ttab');"
    assert next(iter(sqldump.rows(sql, "t")))["a"] == "line\none\ttab"


def test_a_dump_without_column_lists_is_refused():
    """
    `--complete-insert` is required. Guessing at column order would attach one
    column's data to another's name and nothing downstream would notice.
    """
    sql = "CREATE TABLE `t` (\n) ENGINE\nINSERT INTO `t` VALUES (1, 'x');"
    with pytest.raises(sqldump.DumpFormatError, match="complete-insert"):
        list(sqldump.rows(sql, "t"))


def test_a_short_row_raises_rather_than_being_silently_dropped():
    sql = "INSERT INTO `t` (`a`, `b`, `c`) VALUES (1, 2);"
    with pytest.raises(sqldump.DumpFormatError, match="expected 3"):
        list(sqldump.rows(sql, "t"))


def test_table_names_come_from_create_statements():
    sql = "CREATE TABLE `alpha` (\nCREATE TABLE `beta` (\n"
    assert sqldump.table_names(sql) == ["alpha", "beta"]


def test_fingerprint_is_stable_and_content_dependent():
    assert sqldump.fingerprint("a") == sqldump.fingerprint("a")
    assert sqldump.fingerprint("a") != sqldump.fingerprint("b")
