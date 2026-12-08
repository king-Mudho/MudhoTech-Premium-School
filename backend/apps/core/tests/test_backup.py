"""
Backup and restore.

The tests that matter here are the ones about **refusal**: a backup module that
cheerfully reports success is worse than none, because it is the thing a school
stops checking. So most of what follows is about the paths where it must say no.

The end-to-end drill — dump, restore into a scratch database, compare — needs
`pg_dump`, `pg_restore`, `createdb` and `dropdb` on PATH **at the server's major
version**, and creates a real database. It skips where either is not true, with
the reason stated, rather than quietly passing.

It has been run for real: against PostgreSQL 18 with matching tools, a 1 MB
archive of a seeded school restored into a scratch database with the control
counts, the money totals and the ledger identity all matching — and failed
correctly when the manifest was tampered with.
"""

import json
import shutil
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.db.backends.base.base import BaseDatabaseWrapper

from apps.core import backup as backup_service

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def client_tools_from_path(settings):
    # A developer's .env may point POSTGRES_CLIENT_BIN somewhere else (or at a
    # folder that no longer exists). These tests decide that setting for
    # themselves: by default the tools come from PATH, and the tests about
    # the setting set it explicitly.
    settings.POSTGRES_CLIENT_BIN = ""

@pytest.fixture
def allow_restore_connection(monkeypatch, django_db_blocker):
    # The unique scratch alias is registered after Django fixed its test-case
    # allowlist. Permit that alias only; keep the guard for all other databases.
    guarded = BaseDatabaseWrapper.ensure_connection
    real = django_db_blocker._real_ensure_connection
    assert real is not None

    def ensure(self, *args, **kwargs):
        if self.alias.startswith("_restore_drill_"):
            return real(self, *args, **kwargs)
        return guarded(self, *args, **kwargs)

    monkeypatch.setattr(BaseDatabaseWrapper, "ensure_connection", ensure)

PG_TOOLS = ("pg_dump", "pg_restore", "createdb", "dropdb")
has_pg_tools = all(shutil.which(tool) for tool in PG_TOOLS)
needs_pg = pytest.mark.skipif(
    not has_pg_tools, reason="PostgreSQL client tools are not on PATH"
)


@pytest.fixture
def matching_versions(db):
    """
    Skip when the local `pg_dump` is a different major version from the server.

    Not a workaround — the mismatch is a real failure and `check_versions`
    refuses it, which is tested separately. It is skipped *here* because these
    tests are about backup and restore, and a machine whose tools do not match
    its server cannot exercise them. The reason is stated rather than hidden.
    """
    client, server = backup_service.client_server_versions()
    if client != server:
        pytest.skip(
            f"pg_dump is PostgreSQL {client} and the server is {server}; "
            f"an end-to-end drill needs matching versions"
        )
    return client


# ------------------------------------------------------------------- refusals


def test_backup_collision_never_overwrites_an_existing_archive(tmp_path, monkeypatch):
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 17, tzinfo=timezone.utc)

    monkeypatch.setattr(backup_service, "datetime", FrozenDatetime)
    monkeypatch.setattr(backup_service, "uuid4", lambda: SimpleNamespace(hex="a" * 32))

    def fake_dump(command, env, *, what):
        Path(command[command.index("--file") + 1]).write_bytes(b"original backup")

    monkeypatch.setattr(backup_service, "_run", fake_dump)
    first = backup_service.dump(tmp_path, include_media=False, skip_version_check=True)
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.dump(tmp_path, include_media=False, skip_version_check=True)
    assert exc.value.code == "archive_exists"
    assert first.path.read_bytes() == b"original backup"
    assert first.manifest_path.exists()


def test_failed_dump_removes_its_reserved_archive(tmp_path, monkeypatch):
    def fail_dump(command, env, *, what):
        Path(command[command.index("--file") + 1]).write_bytes(b"partial")
        raise backup_service.BackupError("tool_failed", "Synthetic failure")

    monkeypatch.setattr(backup_service, "_run", fail_dump)
    with pytest.raises(backup_service.BackupError):
        backup_service.dump(tmp_path, include_media=False, skip_version_check=True)
    assert list(tmp_path.glob("*.dump")) == []


def test_a_drill_refuses_to_target_the_live_database(tmp_path):
    """
    ★ The one mistake that would be unrecoverable.

    `verify()` creates and later drops its target. Pointed at the live database it
    would destroy the thing it exists to protect, so the name is checked rather
    than trusted — before anything is dropped.
    """
    from django.db import connections

    live = connections["default"].settings_dict["NAME"]
    archive = tmp_path / "x.dump"
    archive.write_bytes(b"not really an archive")
    (tmp_path / "x.manifest.json").write_text(
        json.dumps({"archive_sha256": backup_service._sha256(archive)}),
        encoding="utf-8",
    )

    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.verify(archive, scratch_database=live)
    assert exc.value.code == "scratch_is_live"


def test_drill_never_drops_an_existing_target_if_create_fails(tmp_path, monkeypatch):
    archive = tmp_path / "x.dump"
    archive.write_bytes(b"synthetic archive")
    archive.with_suffix(".manifest.json").write_text(
        json.dumps({"archive_sha256": backup_service._sha256(archive)}), encoding="utf-8"
    )
    calls = []

    def fail_create(command, env, what):
        calls.append(command[0])
        raise backup_service.BackupError("tool_failed", "Database already exists")

    monkeypatch.setattr(backup_service, "_run", fail_create)
    with pytest.raises(backup_service.BackupError):
        backup_service.verify(archive, scratch_database="existing_scratch_fixture")
    assert calls == ["createdb"], "An existing database must never be dropped"


@pytest.mark.parametrize("name", ["--help", "bad name", "a;drop", "", "x" * 64])
def test_drill_rejects_unsafe_scratch_database_names(tmp_path, monkeypatch, name):
    archive = tmp_path / "x.dump"
    archive.write_bytes(b"synthetic archive")
    archive.with_suffix(".manifest.json").write_text(
        json.dumps({"archive_sha256": backup_service._sha256(archive)}), encoding="utf-8"
    )
    monkeypatch.setattr(backup_service, "_run", lambda *args, **kwargs: pytest.fail("No tool should run"))
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.verify(archive, scratch_database=name)
    assert exc.value.code == "invalid_scratch_name"


def test_an_archive_without_a_manifest_is_refused(tmp_path):
    """
    Without the manifest there is nothing to check the restore *against*, and a
    restore nobody checks is the failure mode this module exists to answer.
    """
    archive = tmp_path / "orphan.dump"
    archive.write_bytes(b"...")

    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.verify(archive, scratch_database="scratch_never_used")
    assert exc.value.code == "no_manifest"


def test_a_truncated_archive_is_caught_before_it_is_restored(tmp_path):
    """
    A backup half-written by a full disk still exists as a file. The SHA-256 in
    the manifest is what tells the difference.
    """
    archive = tmp_path / "short.dump"
    archive.write_bytes(b"the original contents")
    manifest = tmp_path / "short.manifest.json"
    manifest.write_text(
        json.dumps({"archive_sha256": backup_service._sha256(archive)}),
        encoding="utf-8",
    )

    archive.write_bytes(b"truncated")

    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.verify(archive, scratch_database="scratch_never_used")
    assert exc.value.code == "archive_corrupt"


@pytest.mark.parametrize("media_name,media_contents,expected", [
    ("media.tar.gz", None, "media_missing"),
    ("media.tar.gz", b"changed", "media_corrupt"),
    ("../outside.tar.gz", None, "invalid_media_archive"),
    ("..\\outside.tar.gz", None, "invalid_media_archive"),
])
def test_media_archive_is_checked_before_any_restore(tmp_path, monkeypatch, media_name, media_contents, expected):
    archive = tmp_path / "backup.dump"
    archive.write_bytes(b"database")
    if media_contents is not None:
        (tmp_path / "media.tar.gz").write_bytes(media_contents)
    archive.with_suffix(".manifest.json").write_text(json.dumps({
        "archive_sha256": backup_service._sha256(archive),
        "media_archive": media_name, "media_sha256": "0" * 64,
    }), encoding="utf-8")
    monkeypatch.setattr(backup_service, "_run", lambda *args, **kwargs: pytest.fail("No database tool should run"))
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.verify(archive, scratch_database="synthetic_scratch")
    assert exc.value.code == expected


def test_valid_media_checksum_allows_restore_to_start(tmp_path, monkeypatch):
    archive = tmp_path / "backup.dump"
    media = tmp_path / "media.tar.gz"
    archive.write_bytes(b"database")
    media.write_bytes(b"synthetic media")
    archive.with_suffix(".manifest.json").write_text(json.dumps({
        "archive_sha256": backup_service._sha256(archive),
        "media_archive": media.name, "media_sha256": backup_service._sha256(media),
    }), encoding="utf-8")
    calls = []

    def stop_at_create(command, env, what):
        calls.append(command[0])
        raise backup_service.BackupError("test_stop", "Stopped before creating a database")

    monkeypatch.setattr(backup_service, "_run", stop_at_create)
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.verify(archive, scratch_database="synthetic_scratch")
    assert exc.value.code == "test_stop" and calls == ["createdb"]


def test_pruning_never_leaves_nothing(tmp_path):
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.prune(tmp_path, keep=0)
    assert exc.value.code == "keep_too_low"


def test_pruning_keeps_the_newest_and_takes_the_manifest_with_it(tmp_path):
    import os
    import time

    for index in range(4):
        archive = tmp_path / f"db-{index}.dump"
        archive.write_bytes(b"x")
        archive.with_suffix(".manifest.json").write_text("{}", encoding="utf-8")
        # Distinct mtimes, so "newest" is not down to filesystem resolution.
        os.utime(archive, (time.time() + index, time.time() + index))

    removed = backup_service.prune(tmp_path, keep=2)

    assert len(removed) == 2
    assert sorted(p.name for p in tmp_path.glob("*.dump")) == [
        "db-2.dump",
        "db-3.dump",
    ]
    # An orphaned manifest would make a later drill fail on the wrong thing.
    assert sorted(p.name for p in tmp_path.glob("*.manifest.json")) == [
        "db-2.manifest.json",
        "db-3.manifest.json",
    ]


def test_a_missing_pg_tool_says_so_rather_than_failing_obscurely(tmp_path, monkeypatch):
    monkeypatch.setattr(
        backup_service.subprocess,
        "run",
        lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()),
    )
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.dump(tmp_path, skip_version_check=True)
    assert exc.value.code == "tool_missing"
    assert "PATH" in exc.value.message


def test_configured_client_directory_is_used_for_backup_tools(tmp_path, settings):
    import os

    settings.POSTGRES_CLIENT_BIN = str(tmp_path)
    env = backup_service._pg_env({})
    assert env["PATH"].split(os.pathsep)[0] == str(tmp_path)


def test_configured_client_executable_is_resolved_directly(tmp_path, settings, monkeypatch):
    from types import SimpleNamespace
    import os

    settings.POSTGRES_CLIENT_BIN = str(tmp_path)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr(backup_service.subprocess, "run", run)
    assert backup_service._run(["pg_dump", "--version"], {}, what="version") == "ok"
    assert Path(calls[0][0]) == tmp_path / ("pg_dump.exe" if os.name == "nt" else "pg_dump")


@pytest.mark.parametrize(
    ("stderr", "category"),
    [
        ("server closed the connection unexpectedly\nprivate record", "database connection was interrupted"),
        ("password authentication failed for user secret-user", "database authentication failed"),
        ("could not connect to server: Connection refused", "database connection could not be established"),
        ("No space left on device", "storage is full"),
        ("permission denied for relation confidential", "a required database or file permission was denied"),
        ("unexpected SQL containing private record", "unclassified client error"),
    ],
)
def test_client_failure_reports_safe_category_not_stderr(stderr, category, settings, monkeypatch):
    from types import SimpleNamespace

    settings.POSTGRES_CLIENT_BIN = ""
    monkeypatch.setattr(
        backup_service.subprocess, "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr=stderr),
    )
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service._run(["pg_dump"], {}, what="pg_dump")
    assert exc.value.code == "command_failed"
    assert category in str(exc.value)
    assert stderr not in str(exc.value)
    assert "secret-user" not in str(exc.value)
    assert "private record" not in str(exc.value)
    assert "confidential" not in str(exc.value)


def test_nonexistent_client_directory_is_reported(tmp_path, settings):
    settings.POSTGRES_CLIENT_BIN = str(tmp_path / "missing")
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service._pg_env({})
    assert exc.value.code == "tool_missing"


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_real_existing_scratch_database_is_not_overwritten(tmp_path, transactional_db, matching_versions):
    from uuid import uuid4
    from django.core.management import call_command
    from django.db import connection

    call_command("seed_foundation", verbosity=0)
    name = f"mudhotech_existing_{uuid4().hex[:16]}"
    assert name.startswith("mudhotech_existing_") and name.isidentifier()
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name])
        assert cursor.fetchone() is None
        cursor.execute(f'CREATE DATABASE "{name}"')
        cursor.execute("SELECT oid FROM pg_database WHERE datname = %s", [name])
        original_oid = cursor.fetchone()[0]
    try:
        archive = backup_service.dump(tmp_path, include_media=False)
        with pytest.raises(backup_service.BackupError):
            backup_service.verify(archive.path, scratch_database=name)
        with connection.cursor() as cursor:
            cursor.execute("SELECT oid FROM pg_database WHERE datname = %s", [name])
            assert cursor.fetchone()[0] == original_oid
    finally:
        # This random, validated name was created by this test immediately above.
        with connection.cursor() as cursor:
            cursor.execute(f'DROP DATABASE "{name}"')


def test_a_client_newer_than_the_server_is_refused(monkeypatch):
    """
    ★ Found by the restore drill on its first real run against real data.

    `pg_dump` 18 writes `SET transaction_timeout = 0;` into its archive.
    PostgreSQL 16 does not know that parameter, so `pg_restore` reports
    "errors ignored on restore: 1" — a *warning*, at restore time, on the night
    somebody needs the data. The archive is not obviously broken; it restores
    almost completely, which is the worst kind of backup.

    Refused at backup time, where it costs nothing.
    """
    monkeypatch.setattr(
        backup_service, "client_server_versions", lambda alias="default": (18, 16)
    )
    with pytest.raises(backup_service.BackupError) as exc:
        backup_service.check_versions()
    assert exc.value.code == "version_mismatch"
    assert "18" in exc.value.message and "16" in exc.value.message


def test_matching_versions_pass_the_check(monkeypatch):
    monkeypatch.setattr(
        backup_service, "client_server_versions", lambda alias="default": (16, 16)
    )
    backup_service.check_versions()


@pytest.mark.parametrize(
    "text,expected",
    [
        ("pg_dump (PostgreSQL) 18.6", 18),
        ("pg_dump (PostgreSQL) 16.14", 16),
        ("16.4 (Debian 16.4-1.pgdg120+1)", 16),
    ],
)
def test_versions_are_read_from_what_the_tools_actually_print(text, expected):
    assert backup_service._major(text) == expected


# ------------------------------------------------------------- the credentials


def test_the_password_goes_through_the_environment_not_the_command_line():
    """
    ★ `argv` is world-readable through `ps`. A database password in a process
    listing is a credential disclosure whether or not anybody is looking — and
    this project has already found 1,613 plaintext passwords lying around in
    this repository's own backup files.
    """
    db = {"PASSWORD": "s3cret", "HOST": "db", "PORT": 5432, "USER": "school"}

    env = backup_service._pg_env(db)
    args = backup_service._pg_args(db)

    assert env["PGPASSWORD"] == "s3cret"
    assert "s3cret" not in " ".join(str(part) for part in args)


# ------------------------------------------------------------- the manifest


@needs_pg
def test_a_backup_records_what_it_holds(tmp_path, seeded, matching_versions):
    result = backup_service.dump(tmp_path, include_media=False)

    assert result.path.exists()
    assert result.manifest_path.exists()

    manifest = result.manifest
    assert manifest["archive_sha256"] == backup_service._sha256(result.path)
    assert set(manifest["control_counts"]) == set(backup_service.CONTROL_TABLES)
    assert set(manifest["money"]) == {
        "payments",
        "invoices",
        "ledger_debit",
        "ledger_credit",
    }
    # A restore into a schema built by different migrations is how a
    # "successful" restore produces a database nothing can read.
    assert manifest["migration_head"]
    assert manifest["verified"] is False, (
        "a freshly written backup must not claim to be verified"
    )


@needs_pg
def test_media_is_backed_up_alongside_the_database(
    tmp_path, settings, matching_versions
):
    """
    Learner photographs are not in the database. A database-only backup restores
    a school whose files are all broken links.
    """
    media = Path(settings.MEDIA_ROOT)
    media.mkdir(parents=True, exist_ok=True)
    (media / "learners").mkdir(exist_ok=True)
    (media / "learners" / "photo.txt").write_text("a photograph", encoding="utf-8")

    result = backup_service.dump(tmp_path, include_media=True)

    assert result.manifest["media_archive"], "media was not backed up"
    assert (tmp_path / result.manifest["media_archive"]).exists()


@needs_pg
def test_an_empty_media_root_is_not_an_error(tmp_path, settings, matching_versions):
    result = backup_service.dump(tmp_path, include_media=True)
    assert result.manifest["media_archive"] is None


# --------------------------------------------------------------- the drill


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_manifest_matches_dump_when_a_learner_is_added_during_backup(tmp_path, transactional_db, matching_versions, allow_restore_connection, monkeypatch):
    from datetime import date
    from uuid import uuid4
    from django.core.management import call_command
    from apps.billing.models import Payment
    from apps.learners.models import Learner

    call_command("seed_foundation", verbosity=0)
    before = Learner.objects.count()
    before_money = backup_service._money_totals()["payments"]
    real_run = backup_service._run

    def add_after_snapshot(command, env, *, what):
        if what == "pg_dump":
            learner = Learner.objects.create(admission_no="SYN-AFTER-SNAPSHOT", first_name="Concurrent", last_name="Learner", gender="female")
            Payment.objects.create(number="SYN-AFTER-SNAPSHOT", learner=learner, received_on=date(2026, 1, 1), amount=Decimal("12.3400"))
        return real_run(command, env, what=what)

    monkeypatch.setattr(backup_service, "_run", add_after_snapshot)
    backup = backup_service.dump(tmp_path, include_media=False)
    assert Learner.objects.count() == before + 1
    assert backup.manifest["database_snapshot_consistent"] is True
    assert backup.manifest["control_counts"]["learners_learner"] == before
    assert backup.manifest["money"]["payments"] == before_money
    result = backup_service.verify(backup.path, scratch_database=f"mudhotech_drill_{uuid4().hex[:16]}")
    assert result["passed"], result["findings"]


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_database_and_private_media_recover_together(tmp_path, settings, transactional_db, matching_versions, allow_restore_connection):
    from uuid import uuid4
    from django.core.management import call_command
    from apps.core.media_restore import restore_to_staging
    from apps.learners.models import Learner

    call_command("seed_foundation", verbosity=0)
    Learner.objects.create(admission_no="SYN-BACKUP", first_name="Synthetic", last_name="Learner", gender="female")
    for root, filename, contents in ((settings.MEDIA_ROOT, "photo.txt", b"photo"), (settings.PRIVATE_HOMEWORK_ROOT, "answer.txt", b"answer"), (settings.PRIVATE_ADMISSION_ROOT, "certificate.txt", b"certificate")):
        root.mkdir(parents=True, exist_ok=True)
        (root / filename).write_bytes(contents)
    backup = backup_service.dump(tmp_path, include_media=True)
    result = backup_service.verify(backup.path, scratch_database=f"mudhotech_drill_{uuid4().hex[:16]}")
    assert result["passed"], result["findings"]
    stage = tmp_path / "isolated-stage"
    assert restore_to_staging(backup.manifest_path, stage)["files"] == 3
    assert (stage / "media" / "photo.txt").read_bytes() == b"photo"
    assert (stage / "private_homework_submissions" / "answer.txt").read_bytes() == b"answer"
    assert (stage / "private_admission_documents" / "certificate.txt").read_bytes() == b"certificate"


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_a_backup_restores_and_the_money_survives(
    tmp_path, transactional_db, matching_versions, allow_restore_connection
):
    """
    ★ The whole point, end to end.

    Real data in, `pg_dump` out, `pg_restore` into a scratch database, and the
    control counts, the money totals and the ledger identity all compared
    against the manifest.
    """
    from datetime import date
    from uuid import uuid4
    from django.core.management import call_command

    from apps.billing.models import Payment
    from apps.learners.models import Learner

    call_command("seed_foundation", verbosity=0)
    learner = Learner.objects.create(
        admission_no="BKP001", first_name="Backup", last_name="Test", gender="female"
    )
    Payment.objects.create(
        number="RCPT-BKP-1",
        learner=learner,
        received_on=date(2026, 3, 1),
        amount=Decimal("123.4500"),
    )

    result = backup_service.dump(tmp_path, include_media=False)
    assert result.manifest["money"]["payments"] == "123.4500"

    outcome = backup_service.verify(
        result.path, scratch_database=f"mudhotech_drill_{uuid4().hex[:16]}"
    )

    assert outcome["passed"], outcome["findings"]
    assert outcome["manifest"]["verified"] is True

    # The manifest on disk is updated, so a later reader can tell a verified
    # backup from an unverified one without re-running the drill.
    written = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert written["verified"] is True
    assert written["verified_at"]


@needs_pg
@pytest.mark.django_db(transaction=True)
def test_a_restore_that_loses_rows_is_reported(tmp_path, transactional_db, matching_versions, allow_restore_connection):
    """
    The drill has to be able to fail, or it is decoration.

    The manifest is tampered with rather than the archive, which is the same
    comparison from the other side and does not need a corrupt dump to exist.
    """
    from uuid import uuid4
    from django.core.management import call_command

    call_command("seed_foundation", verbosity=0)
    result = backup_service.dump(tmp_path, include_media=False)

    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    manifest["control_counts"]["accounts_user"] += 99
    result.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    outcome = backup_service.verify(
        result.path, scratch_database=f"mudhotech_drill_{uuid4().hex[:16]}"
    )

    assert not outcome["passed"]
    assert any("accounts_user" in finding for finding in outcome["findings"])
