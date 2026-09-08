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
from decimal import Decimal
from pathlib import Path

import pytest

from apps.core import backup as backup_service

pytestmark = pytest.mark.django_db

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


def test_a_drill_refuses_to_target_the_live_database(tmp_path):
    """
    ★ The one mistake that would be unrecoverable.

    `verify()` drops and recreates its target. Pointed at the live database it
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
def test_a_backup_restores_and_the_money_survives(
    tmp_path, seeded, matching_versions
):
    """
    ★ The whole point, end to end.

    Real data in, `pg_dump` out, `pg_restore` into a scratch database, and the
    control counts, the money totals and the ledger identity all compared
    against the manifest.
    """
    from datetime import date

    from apps.billing.models import Payment
    from apps.learners.models import Learner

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
        result.path, scratch_database="mudhotech_restore_drill_test"
    )

    assert outcome["passed"], outcome["findings"]
    assert outcome["manifest"]["verified"] is True

    # The manifest on disk is updated, so a later reader can tell a verified
    # backup from an unverified one without re-running the drill.
    written = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    assert written["verified"] is True
    assert written["verified_at"]


@needs_pg
def test_a_restore_that_loses_rows_is_reported(tmp_path, seeded, matching_versions):
    """
    The drill has to be able to fail, or it is decoration.

    The manifest is tampered with rather than the archive, which is the same
    comparison from the other side and does not need a corrupt dump to exist.
    """
    result = backup_service.dump(tmp_path, include_media=False)

    manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
    manifest["control_counts"]["accounts_user"] += 99
    result.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    outcome = backup_service.verify(
        result.path, scratch_database="mudhotech_restore_drill_test"
    )

    assert not outcome["passed"]
    assert any("accounts_user" in finding for finding in outcome["findings"])
