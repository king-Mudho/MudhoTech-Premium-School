"""
Baseline capture — what the legacy MKS data actually contains.

Blueprint §13 asked for this **before** Foundation began, and it did not happen.
It is being taken now, which is worth stating plainly: the later a baseline is
captured, the more of the legacy system's drift is already inside it. What
follows is therefore a record of the data as it stands in the dumps present in
the repository, not a record of the data as it stood when the rebuild started.

Why it matters: the legacy system has **no test suite**. This is the only
comparison set that will ever exist, so migration and parity testing are checked
against it. Blueprint §13 is explicit that figures known to be wrong are
captured too — so that a later divergence is *explained* rather than discovered.

What this reads
---------------
SQL dumps only. It opens no database, starts no service, and touches nothing in
`mks/`. That keeps it reproducible on any machine with the dumps, and keeps it
safe to run repeatedly. To capture a live database, dump it first with
`--complete-insert` and delete the dump afterwards; it contains real student
data and must never be committed.

Which source is the baseline
----------------------------
The five dumps in the repository are **not** the production database. The live
`melsoftzimco_mksec` holds 177 tables / 3,766 rows / 98 students / 1,085 exam
results, where the fullest dump holds 6 students and **no exam results at all**.
`melsoftzimco_mksec` is the migration source; the dump captures are kept only
for comparison. See `docs/BASELINE.md`.

What this does NOT capture
--------------------------
The **rendered output** of legacy screens — a printed fee statement, a trial
balance as the view file computes it. Those figures are produced by PHP inside
view files (modules 26 and 27 found 40 and 38 raw queries in templates
respectively), so reproducing them means running the legacy application against
a loaded database. That is a separate step with its own risks, and it is
recorded as such rather than half-done here.

Usage
-----
    python tools/baseline/capture.py --dump "path/to/mp (2).sql" --out baseline.json
    python tools/baseline/capture.py --compare baseline.json other.json
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

#: Tables whose contents are the migration's obligation — the ones carrying
#: money, people, or history that must survive intact. Everything else is
#: counted but not summed.
CONTROL_TABLES = {
    "students": ["id"],
    "staff": ["id"],
    "student_session": ["id"],
    "student_fees_master": ["id"],
    "student_fees_deposite": ["id", "amount"],
    "student_fees_discount": ["id"],
    "customer_invoice": ["id"],
    "supplier_invoice": ["id"],
    "journal": ["id"],
    "cashbook": ["id"],
    "glledger_account": ["id"],
    "uniformpos": ["id"],
    "unif_stock_level": ["id", "qnty_on_hand"],
    "unif_stock_mgnt": ["id"],
    "staff_payslip": ["id"],
    "exam_results": ["id"],
    "attendence": ["id"],
    "book_issues": ["id"],
    "item_stock": ["id"],
    "assets": ["id"],
}

#: Figures already known to be wrong, recorded so a divergence later is
#: explained rather than discovered. Each entry names the module that found it.
KNOWN_WRONG = [
    {
        "table": "unif_stock_mgnt",
        "column": "qnty_on_hand",
        "expectation": "some rows are negative",
        "why": (
            "Module 16: `$leftquantity = $quantity2 - $quantityuser;` is written "
            "back with no guard, so stock goes below zero. 10 of 35 rows in the "
            "dumps, down to -85, with matching negative total_cost_price and "
            "profit_loss. Note module 16 first recorded this against "
            "`unif_stock_level`, which is wrong — that table is non-negative in "
            "every source. The live database's unif_stock_mgnt is empty."
        ),
    },
    {
        "table": "unif_stock_mvmnt",
        "column": "*",
        "expectation": "every outbound movement appears twice",
        "why": "Module 16: the pair differs only in how `balance varchar(255)` was formatted.",
    },
    {
        "table": "journal",
        "column": "*",
        "expectation": "empty, despite 127 real payments against 50 configured accounts",
        "why": (
            "Module 9: legacy has no double entry and never posts to the ledger, "
            "so a trial balance drawn from it cannot tie. Measured in the live "
            "database: glledger_account 50, student_fees_deposite 127, "
            "journal 0, cashbook 0."
        ),
    },
    {
        "table": "staff_payslip",
        "column": "net_salary",
        "expectation": "equals whatever was POSTed, not a computed figure",
        "why": (
            "Module 13: `Payroll::payslip()` reads net_salary from the request "
            "and stores it; the server never computes or checks it."
        ),
    },
    {
        "table": "book_issues",
        "column": "return_date",
        "expectation": "means the due date until the book comes back, then the return date",
        "why": "Module 14: one column carrying two meanings, so lateness is unknowable.",
    },
    {
        "table": "item_issue",
        "column": "is_returned",
        "expectation": "inverted — every issue is born 'returned'",
        "why": "Module 15: the flag is inverted at both ends.",
    },
    {
        "table": "front_cms_pages",
        "column": "publish_date",
        "expectation": "'0000-00-00' on the Home row",
        "why": "Module 29: `date NOT NULL` with no default.",
    },
]


def read_dump(path: Path) -> str:
    return io.open(path, encoding="utf-8", errors="replace").read()


def table_names(sql: str) -> list[str]:
    return sorted(set(re.findall(r"^CREATE TABLE `([^`]+)`", sql, re.MULTILINE)))


def _split_rows(block: str) -> list[str]:
    """
    The row tuples of one INSERT, respecting quoted strings.

    A naive split on `),(` breaks on any value containing that sequence, and
    legacy content columns hold HTML.
    """
    rows, depth, current, in_string = [], 0, [], False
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


def _split_values(row: str) -> list[str]:
    values, current, in_string = [], [], False
    i = 0
    while i < len(row):
        ch = row[i]
        if in_string:
            if ch == "\\" and i + 1 < len(row):
                current.append(row[i + 1])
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
            in_string = True
        elif ch == ",":
            values.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    values.append("".join(current).strip())
    return values


def insert_blocks(sql: str, table: str):
    """Every INSERT for one table, as (columns, rows)."""
    pattern = re.compile(
        r"INSERT INTO `" + re.escape(table) + r"` \(([^)]*)\) VALUES", re.MULTILINE
    )
    for match in pattern.finditer(sql):
        columns = [c.strip(" `") for c in match.group(1).split(",")]
        end = _statement_end(sql, match.end())
        yield columns, _split_rows(sql[match.end() : end])


def _statement_end(sql: str, start: int) -> int:
    """
    The `;` that ends this INSERT — not the first one inside a quoted value.

    A plain `sql.find(";")` truncates the statement at the first semicolon in
    the data and silently returns **zero rows** for the table. `amount_detail`
    holds JSON with semicolons in descriptions and HTML entities, so this was
    losing payment rows outright.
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


def count_rows(sql: str, table: str) -> int:
    return sum(len(rows) for _, rows in insert_blocks(sql, table))


def column_stats(sql: str, table: str, column: str) -> dict | None:
    """Count, negatives, and a sum, for a numeric-ish column stored any way."""
    seen = total = negatives = non_numeric = 0
    lowest = None
    for columns, rows in insert_blocks(sql, table):
        if column not in columns:
            return None
        index = columns.index(column)
        for row in rows:
            values = _split_values(row)
            if index >= len(values):
                continue
            raw = values[index].strip()
            if raw in ("NULL", ""):
                continue
            seen += 1
            try:
                value = float(raw)
            except ValueError:
                non_numeric += 1
                continue
            total += value
            if value < 0:
                negatives += 1
                lowest = value if lowest is None else min(lowest, value)
    return {
        "values": seen,
        "sum": round(total, 4),
        "negative_rows": negatives,
        "most_negative": lowest,
        "non_numeric": non_numeric,
    }


def capture(dump_path: Path) -> dict:
    sql = read_dump(dump_path)
    tables = table_names(sql)

    counts, controls = {}, {}
    for table in tables:
        counts[table] = count_rows(sql, table)

    for table, columns in CONTROL_TABLES.items():
        if table not in tables:
            controls[table] = {"present": False}
            continue
        entry = {"present": True, "rows": counts.get(table, 0), "columns": {}}
        for column in columns:
            if column == "id":
                continue
            stats = column_stats(sql, table, column)
            if stats is not None:
                entry["columns"][column] = stats
        controls[table] = entry

    populated = {t: n for t, n in counts.items() if n}
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dump": dump_path.name,
        "dump_sha256": hashlib.sha256(sql.encode("utf-8", "replace")).hexdigest(),
        "dump_bytes": len(sql),
        "tables": len(tables),
        "tables_with_rows": len(populated),
        "tables_empty": len(tables) - len(populated),
        "total_rows": sum(counts.values()),
        "row_counts": counts,
        "control_totals": controls,
        "known_wrong": KNOWN_WRONG,
    }


def compare(left: dict, right: dict) -> list[str]:
    """Differences between two captures, so a re-run is checkable."""
    findings = []
    left_counts, right_counts = left["row_counts"], right["row_counts"]

    for table in sorted(set(left_counts) | set(right_counts)):
        a, b = left_counts.get(table), right_counts.get(table)
        if a is None:
            findings.append(f"+ {table}: absent in {left['dump']}, {b} rows in {right['dump']}")
        elif b is None:
            findings.append(f"- {table}: {a} rows in {left['dump']}, absent in {right['dump']}")
        elif a != b:
            findings.append(f"~ {table}: {a} -> {b}")
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dump", type=Path, help="SQL dump to read")
    parser.add_argument("--out", type=Path, help="where to write the capture")
    parser.add_argument(
        "--compare", nargs=2, type=Path, metavar=("LEFT", "RIGHT"),
        help="compare two captures",
    )
    args = parser.parse_args(argv)

    if args.compare:
        left = json.loads(args.compare[0].read_text(encoding="utf-8"))
        right = json.loads(args.compare[1].read_text(encoding="utf-8"))
        findings = compare(left, right)
        if not findings:
            print("Identical row counts.")
        for line in findings:
            print(line)
        return 0

    if not args.dump:
        parser.error("--dump is required unless --compare is used")

    result = capture(args.dump)
    text = json.dumps(result, indent=2, sort_keys=False)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"{args.dump.name}: {result['tables']} tables, "
              f"{result['total_rows']} rows -> {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
