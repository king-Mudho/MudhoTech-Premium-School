"""Restore a checksummed media archive into a newly created staging directory."""
from __future__ import annotations

import json
import ntpath
import os
import shutil
import tarfile
from pathlib import Path, PurePosixPath

from django.conf import settings

from apps.core.backup import BackupError, _sha256

ROOTS = {"media", "private_homework_submissions", "private_admission_documents"}
MAX_MEMBERS = 100_000
MAX_UNPACKED_BYTES = 10 * 1024**3


def restore_to_staging(manifest_path: Path, destination: Path, *, max_bytes=MAX_UNPACKED_BYTES):
    """Copy regular archive members to a new directory; never replace existing data.

    A failed write may leave a partial staging directory for an operator to
    inspect. It must never be mistaken for a completed restore.
    """
    manifest_path, destination = Path(manifest_path), Path(destination)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupError("invalid_manifest", "The backup manifest could not be read.") from exc
    if not isinstance(manifest, dict):
        raise BackupError("invalid_manifest", "The backup manifest must be an object.")
    name, expected = manifest.get("media_archive"), manifest.get("media_sha256")
    if (not isinstance(name, str) or not name or len(name) > 255 or name in (".", "..")
            or "/" in name or "\\" in name or any(ord(c) < 32 for c in name)
            or not isinstance(expected, str) or len(expected) != 64):
        raise BackupError("invalid_manifest", "The manifest must name a media archive and SHA-256 checksum.")
    archive = manifest_path.parent / name
    try:
        if archive.resolve().parent != manifest_path.parent.resolve() or not archive.is_file():
            raise BackupError("media_missing", "The media archive is missing or outside the backup directory.")
        if _sha256(archive) != expected:
            raise BackupError("media_corrupt", "The media archive does not match its manifest checksum.")
    except OSError as exc:
        raise BackupError("media_unreadable", "The media archive could not be read.") from exc

    target = destination.resolve()
    for live in (settings.MEDIA_ROOT, settings.PRIVATE_HOMEWORK_ROOT, settings.PRIVATE_ADMISSION_ROOT):
        if target.is_relative_to(Path(live).resolve()):
            raise BackupError("live_destination", "Choose a staging directory outside all configured file roots.")
    if destination.exists() or destination.is_symlink():
        raise BackupError("destination_exists", "The staging destination must not already exist.")
    if max_bytes <= 0:
        raise BackupError("invalid_limit", "The unpacked size limit must be positive.")

    try:
        with tarfile.open(archive, "r:gz") as tar:
            seen, files, total = set(), set(), 0
            validated = []
            for member in tar:
                if len(validated) >= MAX_MEMBERS:
                    raise BackupError("archive_too_large", "The media archive has too many members.")
                raw = member.name
                path = PurePosixPath(raw)
                parts = path.parts
                if (not parts or raw.startswith("/") or "\\" in raw or any(c in raw for c in (":", "\x00"))
                        or any(part in (".", "..") or ntpath.isreserved(part) for part in parts)
                        or parts[0] not in ROOTS or (len(parts) == 1 and not member.isdir())
                        or not (member.isdir() or member.isfile())):
                    raise BackupError("unsafe_member", "The media archive contains an unsafe member.")
                key = "/".join(parts).casefold()
                if key in seen:
                    raise BackupError("unsafe_member", "The media archive contains duplicate paths.")
                seen.add(key)
                if member.isfile():
                    files.add(key)
                    total += member.size
                    if member.size < 0 or total > max_bytes:
                        raise BackupError("archive_too_large", "The media archive exceeds the unpacked size limit.")
                validated.append((member, parts, key))
            for _, parts, _ in validated:
                if any("/".join(parts[:n]).casefold() in files for n in range(1, len(parts))):
                    raise BackupError("unsafe_member", "An archive file is also used as a directory.")

            try:
                destination.mkdir(mode=0o700, parents=False, exist_ok=False)
            except FileExistsError as exc:
                raise BackupError("destination_exists", "The staging destination must not already exist.") from exc
            for member, parts, _ in validated:
                output = destination.joinpath(*parts)
                if member.isdir():
                    output.mkdir(mode=0o700, parents=True, exist_ok=True)
                    continue
                output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                source = tar.extractfile(member)
                if source is None:
                    raise BackupError("media_corrupt", "An archive member could not be read.")
                with source, output.open("xb") as target_file:
                    shutil.copyfileobj(source, target_file, length=1024 * 1024)
                if output.stat().st_size != member.size:
                    raise BackupError("media_corrupt", "An archive member has the wrong size.")
                if os.name != "nt":
                    output.chmod(0o600)
    except BackupError:
        raise
    except (OSError, tarfile.TarError, EOFError) as exc:
        raise BackupError("restore_failed", "Media staging failed; inspect any partially created staging directory.") from exc
    return {"files": len(files), "bytes": total, "destination": str(destination)}
