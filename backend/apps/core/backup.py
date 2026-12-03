"""
Taking a backup, and proving one can be restored.

An untested backup is not a backup. That is not a slogan here — it is the
lesson of this specific project: the legacy repository contains five SQL dumps
and four "database_backup" files, two of them tracked in git, and **not one of
them is the production database**. Somebody was taking backups for years. Nobody
ever restored one and looked.

So this module does two things, and the second is the one that matters:

* `dump()` writes a `pg_dump` custom-format archive plus the media tree.
* `verify()` restores an archive into a **scratch database** and checks it —
  row counts against the manifest, and the accounting identity that the ledger
  rests on. A backup that has not been through `verify()` is a file, not a
  restore point.

Credentials never appear in `argv`. `ps` is world-readable on most systems, so
the password goes through the subprocess environment and nowhere else.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tarfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import DatabaseError, connections

#: Tables whose row counts go in the manifest. Not every table — the ones a
#: school would notice the loss of, so a short restore check is meaningful
#: rather than exhaustive.
CONTROL_TABLES = (
    "learners_learner",
    "learners_enrolment",
    "learners_guardian",
    "staff_staffprofile",
    "billing_invoice",
    "billing_payment",
    "billing_paymentallocation",
    "examinations_examresult",
    "finance_journalentry",
    "finance_journalline",
    "accounts_user",
)


class BackupError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass
class Backup:
    """One archive on disk, and what it claims to contain."""

    path: Path
    manifest_path: Path
    manifest: dict = field(default_factory=dict)

    @property
    def size(self) -> int:
        return self.path.stat().st_size


# --------------------------------------------------------------------- helpers


def _db_settings(alias: str = "default") -> dict:
    return connections[alias].settings_dict


def _pg_env(db: dict) -> dict:
    """
    The environment a `pg_*` subprocess runs in.

    `PGPASSWORD` rather than `--password` or a URL: `argv` is visible to every
    user on the box through `ps`, and a database password in a process listing
    is a credential disclosure whether or not anybody is looking.
    """
    env = os.environ.copy()
    client_bin = getattr(settings, "POSTGRES_CLIENT_BIN", "")
    if client_bin:
        path = Path(client_bin)
        if not path.is_dir():
            raise BackupError("tool_missing", "The configured PostgreSQL client directory does not exist.")
        env["PATH"] = str(path) + os.pathsep + env.get("PATH", "")
    if db.get("PASSWORD"):
        env["PGPASSWORD"] = str(db["PASSWORD"])
    return env


def _pg_args(db: dict) -> list[str]:
    args = []
    if db.get("HOST"):
        args += ["--host", str(db["HOST"])]
    if db.get("PORT"):
        args += ["--port", str(db["PORT"])]
    if db.get("USER"):
        args += ["--username", str(db["USER"])]
    return args


def _failure_category(stderr: str) -> str:
    """Classify common client failures without exposing database output."""
    output = stderr.lower()
    if "password authentication failed" in output or "authentication failed" in output:
        return "database authentication failed"
    if "server closed the connection unexpectedly" in output or "connection to server was lost" in output:
        return "database connection was interrupted"
    if "connection refused" in output or "could not connect to server" in output:
        return "database connection could not be established"
    if "no space left on device" in output:
        return "storage is full"
    if "permission denied" in output:
        return "a required database or file permission was denied"
    return "unclassified client error"


def _run(command: list[str], env: dict, *, what: str) -> str:
    executable = command[0]
    client_bin = getattr(settings, "POSTGRES_CLIENT_BIN", "")
    if client_bin and executable in {"pg_dump", "pg_restore", "createdb", "dropdb"}:
        name = executable + (".exe" if os.name == "nt" else "")
        executable = str(Path(client_bin) / name)
    effective_command = [executable, *command[1:]]
    try:
        completed = subprocess.run(
            effective_command, env=env, capture_output=True, text=True, check=False
        )
    except FileNotFoundError as exc:
        raise BackupError(
            "tool_missing",
            f"{command[0]} is not on PATH. PostgreSQL's client tools have to be "
            f"installed wherever backups run.",
        ) from exc
    if completed.returncode != 0:
        # PostgreSQL tools can include connection details, queries or record
        # contents in any stderr line. Never surface raw output to operators.
        category = _failure_category(completed.stderr or "")
        raise BackupError(
            "command_failed",
            f"{what} failed (exit {completed.returncode}): {category}.",
        )
    return completed.stdout


def _major(version: str) -> int:
    """The major number out of "pg_dump (PostgreSQL) 18.6" or "16.4"."""
    match = re.search(r"(\d+)", version)
    if not match:
        raise BackupError("unreadable_version", f"Cannot read a version from {version!r}.")
    return int(match.group(1))


def client_server_versions(alias: str = "default") -> tuple[int, int]:
    """The major version of `pg_dump` on PATH, and of the server it talks to."""
    db = _db_settings(alias)
    client = _major(_run(["pg_dump", "--version"], _pg_env(db), what="pg_dump --version"))
    with connections[alias].cursor() as cursor:
        cursor.execute("SHOW server_version")
        server = _major(cursor.fetchone()[0])
    return client, server


def check_versions(alias: str = "default") -> None:
    """
    ★ Refuse to take a backup with mismatched client tools.

    Found by the restore drill on its first real run: `pg_dump` 18 writes
    `SET transaction_timeout = 0;` into its archive, PostgreSQL 16 does not know
    that parameter, and `pg_restore` reports "errors ignored on restore: 1" —
    a warning, at restore time, on a night when somebody needs the data.

    The archive is not obviously broken. It restores *almost* completely. That
    is the worst kind of backup, so the mismatch is refused up front where it
    costs nothing.
    """
    client, server = client_server_versions(alias)
    if client == server:
        return
    raise BackupError(
        "version_mismatch",
        f"pg_dump is PostgreSQL {client} and the server is {server}. An archive "
        f"written by a newer pg_dump contains statements the older server "
        f"rejects, and pg_restore reports them as ignorable warnings rather "
        f"than failing. Install the client tools matching the server, or run "
        f"pg_dump inside the database container.",
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _restrict(path: Path) -> None:
    """
    Owner-only. A backup holds every learner's date of birth and every payment.

    Best effort: `chmod` is a no-op on Windows, and saying so is better than
    pretending the file is protected there.
    """
    try:
        path.chmod(0o600)
    except (OSError, NotImplementedError):  # pragma: no cover - platform
        pass


def _control_counts(alias: str = "default") -> dict[str, int]:
    with connections[alias].cursor() as cursor:
        return _control_counts_from_cursor(cursor)


def _control_counts_from_cursor(cursor) -> dict[str, int]:
    counts = {}
    for table in CONTROL_TABLES:
        cursor.execute(f'SELECT COUNT(*) FROM "{table}"')
        counts[table] = cursor.fetchone()[0]
    return counts


def _money_totals(alias: str = "default") -> dict[str, str]:
    """
    The figures a restore has to reproduce exactly.

    Row counts prove the tables arrived. These prove the *money* did — and the
    debit/credit pair is the accounting identity, so a restore that breaks it
    has corrupted the ledger even if every row is present.
    """
    with connections[alias].cursor() as cursor:
        return _money_totals_from_cursor(cursor)


def _money_totals_from_cursor(cursor) -> dict[str, str]:
    cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM billing_payment")
    received = cursor.fetchone()[0]
    cursor.execute("SELECT COALESCE(SUM(total), 0) FROM billing_invoice")
    invoiced = cursor.fetchone()[0]
    cursor.execute(
        "SELECT COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0) "
        "FROM finance_journalline"
    )
    debit, credit = cursor.fetchone()
    return {
        "payments": str(received),
        "invoices": str(invoiced),
        "ledger_debit": str(debit),
        "ledger_credit": str(credit),
    }


# ----------------------------------------------------------------- taking one


def dump(
    destination: Path, *, include_media: bool = True, skip_version_check: bool = False
) -> Backup:
    """
    Write a `pg_dump` custom-format archive and a manifest beside it.

    Custom format (`-Fc`) rather than plain SQL: it restores selectively, it
    compresses, and `pg_restore` refuses an archive it cannot read rather than
    executing half of one.

    The client/server version check runs first — see `check_versions`.
    """
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)

    if not skip_version_check:
        check_versions()

    db = _db_settings()
    # A timestamp alone collides when two backups start in the same second.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex
    archive = destination / f"{db['NAME']}-{stamp}.dump"
    # Reserve the path exclusively before passing it to pg_dump, which would
    # otherwise truncate an existing file. The restrictive mode applies from
    # the moment it is created on platforms that support it.
    try:
        descriptor = os.open(archive, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise BackupError("archive_exists", "The backup archive name already exists; retry the backup.") from exc
    os.close(descriptor)
    try:
        # A separate read-only transaction exports the exact snapshot used by
        # pg_dump. The manifest's counts and migration head come from the same
        # transaction, so concurrent commits cannot create false mismatches.
        source = connections["default"].copy(alias="default")
        try:
            source.set_autocommit(False)
            with source.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                cursor.execute("SELECT pg_export_snapshot()")
                snapshot = cursor.fetchone()[0]
                _run(
                    ["pg_dump", *_pg_args(db), "--format", "custom", "--snapshot", snapshot,
                     "--file", str(archive), str(db["NAME"])],
                    _pg_env(db),
                    what="pg_dump",
                )
                control_counts = _control_counts_from_cursor(cursor)
                money = _money_totals_from_cursor(cursor)
                cursor.execute("SELECT app, name FROM django_migrations ORDER BY app, id")
                migration_head = {app: name for app, name in cursor.fetchall()}
            source.rollback()
        except DatabaseError as exc:
            raise BackupError("snapshot_failed", "Could not create or read the database backup snapshot.") from exc
        finally:
            source.close()
    except Exception:
        archive.unlink(missing_ok=True)
        raise
    _restrict(archive)

    media_archive = None
    if include_media:
        media_archive = _dump_media(destination, stamp)

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "database": db["NAME"],
        "archive": archive.name,
        "archive_sha256": _sha256(archive),
        "archive_bytes": archive.stat().st_size,
        "media_archive": media_archive.name if media_archive else None,
        "media_sha256": _sha256(media_archive) if media_archive else None,
        "control_counts": control_counts,
        "money": money,
        "database_snapshot_consistent": True,
        # Restoring into a schema built by different migrations is how a
        # "successful" restore produces a database nothing can read.
        "migration_head": migration_head,
        "verified": False,
    }
    manifest_path = archive.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    _restrict(manifest_path)

    return Backup(path=archive, manifest_path=manifest_path, manifest=manifest)


def _dump_media(destination: Path, stamp: str) -> Path | None:
    """
    The media tree, as a tar.gz.

    Learner photographs and uploaded documents are not in the database, so a
    database-only backup restores a school whose files are all broken links.
    """
    media_root = Path(settings.MEDIA_ROOT)
    private_root = Path(settings.PRIVATE_HOMEWORK_ROOT)
    admission_root = Path(settings.PRIVATE_ADMISSION_ROOT)
    has_media = media_root.exists() and any(media_root.iterdir())
    has_private = private_root.exists() and any(private_root.iterdir())
    has_admission = admission_root.exists() and any(admission_root.iterdir())
    if not has_media and not has_private and not has_admission:
        return None
    archive = destination / f"media-{stamp}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        if has_media:
            tar.add(media_root, arcname="media")
        if has_private:
            tar.add(private_root, arcname="private_homework_submissions")
        if has_admission:
            tar.add(admission_root, arcname="private_admission_documents")
    _restrict(archive)
    return archive


def prune(destination: Path, *, keep: int) -> list[Path]:
    """
    Delete all but the newest `keep` backups.

    Retention is a decision with a cost on both sides — storage against how far
    back a school can recover — so it is a parameter, not a constant, and
    nothing is deleted unless a caller says how many to keep.
    """
    if keep < 1:
        raise BackupError("keep_too_low", "Keep at least one backup.")

    destination = Path(destination)
    archives = sorted(
        destination.glob("*.dump"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    removed = []
    for archive in archives[keep:]:
        for companion in (
            archive,
            archive.with_suffix(".manifest.json"),
        ):
            if companion.exists():
                companion.unlink()
        removed.append(archive)
    return removed


# ------------------------------------------------------------------ proving it


def verify(archive: Path, *, scratch_database: str, drop_after: bool = True) -> dict:
    """
    Restore an archive into a scratch database and check what came back.

    ★ This is the half that makes the other half worth having. The check is not
    "pg_restore exited zero" — it is that the control row counts and the money
    totals match the manifest, and that the ledger still balances.

    The scratch database is **created and dropped by this function**. It must
    not be the live one, and passing the live name is refused rather than
    trusted.
    """
    archive = Path(archive)
    if not archive.exists():
        raise BackupError("no_archive", f"{archive} does not exist.")

    manifest_path = archive.with_suffix(".manifest.json")
    if not manifest_path.exists():
        raise BackupError(
            "no_manifest",
            f"{manifest_path.name} is missing. Without it there is nothing to "
            f"check the restore against, which is the whole point.",
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if _sha256(archive) != manifest["archive_sha256"]:
        raise BackupError(
            "archive_corrupt",
            "The archive's SHA-256 does not match its manifest. It has changed "
            "or been truncated since it was written.",
        )

    media_name = manifest.get("media_archive")
    media_hash = manifest.get("media_sha256")
    if media_name is not None and media_name != "":
        if (not isinstance(media_name, str) or len(media_name) > 255 or any(ord(ch) < 32 for ch in media_name) or media_name in (".", "..")
                or "/" in media_name or "\\" in media_name
                or Path(media_name).name != media_name):
            raise BackupError("invalid_media_archive", "The manifest contains an invalid media archive name.")
        media_path = archive.parent / media_name
        try:
            media_is_local = media_path.resolve().parent == archive.parent.resolve()
        except (OSError, ValueError) as exc:
            raise BackupError("invalid_media_archive", "The manifest contains an invalid media archive name.") from exc
        if not media_is_local or not media_path.is_file():
            raise BackupError("media_missing", "The media archive named in the manifest is missing.")
        try:
            actual_media_hash = _sha256(media_path)
        except OSError as exc:
            raise BackupError("media_unreadable", "The media archive could not be read.") from exc
        if not isinstance(media_hash, str) or actual_media_hash != media_hash:
            raise BackupError("media_corrupt", "The media archive does not match its manifest checksum.")
    elif media_hash:
        raise BackupError("invalid_media_archive", "The manifest names a media checksum without an archive.")

    db = _db_settings()
    if scratch_database == db["NAME"]:
        raise BackupError(
            "scratch_is_live",
            f"{scratch_database!r} is the live database. A restore drill "
            f"creates and drops its target; it must never be the real one.",
        )

    if not isinstance(scratch_database, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", scratch_database):
        raise BackupError("invalid_scratch_name", "Use a scratch database name containing only letters, digits and underscores.")

    env = _pg_env(db)
    args = _pg_args(db)

    # Never drop an existing database to make room for a drill. If the chosen
    # name already exists, createdb fails and the existing data is untouched.
    # Cleanup below is reached only after this invocation created the database.
    _run(["createdb", *args, scratch_database], env, what="createdb")

    try:
        _run(
            ["pg_restore", *args, "--dbname", scratch_database, "--no-owner",
             "--no-privileges", str(archive)],
            env,
            what="pg_restore",
        )
        findings = _check_restored(scratch_database, manifest)
    finally:
        if drop_after:
            _run(["dropdb", *args, "--if-exists", scratch_database], env, what="dropdb")

    passed = not findings
    manifest["verified"] = passed
    manifest["verified_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return {"passed": passed, "findings": findings, "manifest": manifest}


def _check_restored(scratch_database: str, manifest: dict) -> list[str]:
    """What the restored database has to agree with, and what it must satisfy."""
    findings: list[str] = []
    alias = _register_scratch(scratch_database)

    try:
        counts = _control_counts(alias)
        for table, expected in manifest["control_counts"].items():
            actual = counts.get(table)
            if actual != expected:
                findings.append(
                    f"{table}: manifest says {expected}, restored has {actual}"
                )

        money = _money_totals(alias)
        for key, expected in manifest["money"].items():
            if money.get(key) != expected:
                findings.append(
                    f"{key}: manifest says {expected}, restored has {money.get(key)}"
                )

        # The identity the ledger rests on. A restore that loses one side of a
        # journal keeps every row count and still ruins the accounts.
        if money["ledger_debit"] != money["ledger_credit"]:
            findings.append(
                f"the restored ledger does not balance: debit "
                f"{money['ledger_debit']} against credit {money['ledger_credit']}"
            )
    finally:
        connections[alias].close()
        del connections[alias]
        del connections.settings[alias]

    return findings


def _register_scratch(name: str) -> str:
    """Add the scratch database to Django's connections for the length of a check."""
    alias = f"_restore_drill_{uuid4().hex}"
    scratch = dict(_db_settings())
    scratch["NAME"] = name
    connections.settings[alias] = scratch
    return alias
