"""
Where legacy rows come from.

Two implementations, one interface. `SqlDumpSource` is what a real run uses;
`DictSource` is what the tests use, so a loader can be exercised without a
1.5 MB fixture on disk.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable, Iterator, Protocol

from . import sqldump


class LegacySource(Protocol):
    """A frozen, read-only view of one legacy database."""

    @property
    def label(self) -> str:
        """Human-readable: the dump filename, or the schema it came from."""

    @property
    def fingerprint(self) -> str:
        """SHA-256 of the source, so a run can prove what it read."""

    def tables(self) -> list[str]: ...

    def rows(self, table: str) -> Iterator[dict[str, str | None]]: ...

    def count(self, table: str) -> int: ...


class SqlDumpSource:
    """A `mysqldump --complete-insert` file."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._sql = sqldump.read(self.path)
        self._fingerprint = sqldump.fingerprint(self._sql)
        self._tables = sqldump.table_names(self._sql)
        self._cache: dict[str, list[dict[str, str | None]]] = {}

    @property
    def label(self) -> str:
        return self.path.name

    @property
    def fingerprint(self) -> str:
        return self._fingerprint

    def tables(self) -> list[str]:
        return list(self._tables)

    def rows(self, table: str) -> Iterator[dict[str, str | None]]:
        if table not in self._cache:
            # Cached deliberately: loaders resolve foreign keys by walking a
            # parent table repeatedly, and re-parsing a 2 MB dump each time
            # turns a two-minute migration into an hour.
            self._cache[table] = list(sqldump.rows(self._sql, table))
        return iter(self._cache[table])

    def count(self, table: str) -> int:
        return sum(1 for _ in self.rows(table))


class DictSource:
    """
    Rows held in memory.

    Values are stringified on the way in, because that is what a dump gives a
    loader — a test that passes `1` where production passes `"1"` proves
    nothing.
    """

    def __init__(self, tables: dict[str, Iterable[dict]], label: str = "in-memory"):
        self._label = label
        self._tables = {
            name: [self._stringify(row) for row in rows] for name, rows in tables.items()
        }

    @staticmethod
    def _stringify(row: dict) -> dict[str, str | None]:
        return {k: (None if v is None else str(v)) for k, v in row.items()}

    @property
    def label(self) -> str:
        return self._label

    @property
    def fingerprint(self) -> str:
        payload = json.dumps(self._tables, sort_keys=True, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def tables(self) -> list[str]:
        return sorted(self._tables)

    def rows(self, table: str) -> Iterator[dict[str, str | None]]:
        return iter(self._tables.get(table, []))

    def count(self, table: str) -> int:
        return len(self._tables.get(table, []))
