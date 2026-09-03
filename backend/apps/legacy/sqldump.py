"""
A quote-aware reader for `mysqldump` output.

Why parse a dump rather than connect to MySQL
---------------------------------------------
A migration must be **reproducible and auditable**. Reading a live database
while a school is using it gives a torn read — invoices captured before a
payment, payments captured after it — and the run cannot be repeated later to
explain a discrepancy. A dump is a frozen artefact with a SHA-256, so a run can
be repeated byte-for-byte a year from now.

It also means the migration needs no MySQL driver, no network access, and no
credentials, and cannot possibly write to the source.

Why not `sqlparse` or a MySQL driver's own parser
--------------------------------------------------
Neither handles what these dumps actually contain: legacy content columns hold
raw HTML, so a naive `split("),(")` cuts rows in half, and `amount_detail` holds
JSON with escaped quotes inside a single-quoted SQL string.

Requirements on the dump
------------------------
`mysqldump --complete-insert`. Without it the INSERTs carry no column list and
there is nothing to map values onto; this module raises rather than guessing.

Note: `tools/baseline/capture.py` carries its own copy of this parser on
purpose — it must run on a machine with no Django and no virtualenv. The two are
held together by `tests/test_parser_agreement.py`, which fails if they ever
disagree about the same dump.
"""

from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path
from typing import Iterator

#: Values mysqldump writes unquoted that are not data.
_SQL_NULL = "NULL"


class DumpFormatError(Exception):
    """The dump cannot be read the way this module needs to read it."""


def read(path: Path) -> str:
    return io.open(path, encoding="utf-8", errors="replace").read()


def fingerprint(sql: str) -> str:
    return hashlib.sha256(sql.encode("utf-8", "replace")).hexdigest()


def table_names(sql: str) -> list[str]:
    return sorted(set(re.findall(r"^CREATE TABLE `([^`]+)`", sql, re.MULTILINE)))


def split_rows(block: str) -> list[str]:
    """
    The row tuples of one INSERT's VALUES clause, respecting quoted strings.

    Tracks quote state and backslash escapes, so `('<a href="x">, (y)</a>')`
    stays one row instead of becoming three.
    """
    rows: list[str] = []
    current: list[str] = []
    depth = 0
    in_string = False
    i = 0
    while i < len(block):
        ch = block[i]
        if in_string:
            current.append(ch)
            if ch == "\\":
                if i + 1 < len(block):
                    current.append(block[i + 1])
                    i += 2
                    continue
            elif ch == "'":
                # `''` is an escaped quote, not the end of the string.
                if i + 1 < len(block) and block[i + 1] == "'":
                    current.append("'")
                    i += 2
                    continue
                in_string = False
        elif ch == "'":
            in_string = True
            current.append(ch)
        elif ch == "(":
            depth += 1
            if depth == 1:
                current = []
                i += 1
                continue
            current.append(ch)
        elif ch == ")":
            depth -= 1
            if depth == 0:
                rows.append("".join(current))
                current = []
                i += 1
                continue
            current.append(ch)
        elif depth > 0:
            current.append(ch)
        i += 1
    return rows


def split_values(row: str) -> list[str | None]:
    """
    One row's values, unquoted and unescaped.

    Returns `None` for SQL NULL so a caller can tell it apart from the string
    `'NULL'` — which the legacy data does contain, in `sch_settings.email`
    among others.
    """
    values: list[str | None] = []
    current: list[str] = []
    quoted = False
    in_string = False
    i = 0
    while i < len(row):
        ch = row[i]
        if in_string:
            if ch == "\\" and i + 1 < len(row):
                current.append(_unescape(row[i + 1]))
                i += 2
                continue
            if ch == "'":
                if i + 1 < len(row) and row[i + 1] == "'":
                    current.append("'")
                    i += 2
                    continue
                in_string = False
                i += 1
                continue
            current.append(ch)
        elif ch == "'":
            # Whitespace between the comma and the opening quote is separator,
            # not data. Without this every quoted value arrives with a leading
            # space and `sessions.session` reads as " 2025" — which then fails
            # to match the same label written without one.
            if "".join(current).strip() == "":
                current = []
            in_string = True
            quoted = True
        elif ch == ",":
            values.append(_finish(current, quoted))
            current, quoted = [], False
        else:
            current.append(ch)
        i += 1
    values.append(_finish(current, quoted))
    return values


_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "b": "\b", "Z": "\x1a"}


def _unescape(ch: str) -> str:
    return _ESCAPES.get(ch, ch)


def _finish(chars: list[str], quoted: bool) -> str | None:
    text = "".join(chars)
    if not quoted:
        stripped = text.strip()
        if stripped == _SQL_NULL:
            return None
        return stripped
    return text


def insert_blocks(sql: str, table: str) -> Iterator[tuple[list[str], list[str]]]:
    """Every INSERT for one table, as (column names, raw row tuples)."""
    header = re.compile(
        r"INSERT INTO `" + re.escape(table) + r"`\s*\(([^)]*)\)\s*VALUES", re.MULTILINE
    )
    bare = re.compile(r"INSERT INTO `" + re.escape(table) + r"`\s+VALUES", re.MULTILINE)

    found = False
    for match in header.finditer(sql):
        found = True
        columns = [c.strip(" `") for c in match.group(1).split(",")]
        end = _statement_end(sql, match.end())
        yield columns, split_rows(sql[match.end() : end])

    if not found and bare.search(sql):
        raise DumpFormatError(
            f"`{table}` was dumped without a column list. Re-dump with "
            f"`mysqldump --complete-insert`; this module will not guess at "
            f"column order."
        )


def _statement_end(sql: str, start: int) -> int:
    """
    The `;` that ends this INSERT — not the first one inside a quoted value.

    `amount_detail` holds JSON with semicolons in HTML entities, so scanning for
    the next `;` naively truncates the statement and silently loses rows.
    """
    i = start
    in_string = False
    while i < len(sql):
        ch = sql[i]
        if in_string:
            if ch == "\\":
                i += 2
                continue
            if ch == "'":
                if i + 1 < len(sql) and sql[i + 1] == "'":
                    i += 2
                    continue
                in_string = False
        elif ch == "'":
            in_string = True
        elif ch == ";":
            return i
        i += 1
    return len(sql)


def rows(sql: str, table: str) -> Iterator[dict[str, str | None]]:
    """Every row of one table as a dict, in dump order."""
    for columns, raw_rows in insert_blocks(sql, table):
        width = len(columns)
        for raw in raw_rows:
            values = split_values(raw)
            if len(values) != width:
                # Short or long rows mean the parse went wrong; losing money
                # rows silently is exactly what this migration must not do.
                raise DumpFormatError(
                    f"`{table}`: expected {width} values, parsed {len(values)}"
                )
            yield dict(zip(columns, values))
