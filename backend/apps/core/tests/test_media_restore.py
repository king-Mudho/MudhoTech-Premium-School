import io
import json
import tarfile

import pytest
from django.core.management import call_command

from apps.core.backup import BackupError, _dump_media, _sha256
from apps.core.media_restore import restore_to_staging


def manifest_for(tmp_path, archive):
    manifest = tmp_path / "synthetic.manifest.json"
    manifest.write_text(json.dumps({"media_archive": archive.name, "media_sha256": _sha256(archive)}), encoding="utf-8")
    return manifest


def test_stages_public_and_private_files_with_no_live_overwrite(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path / "live" / "media"
    settings.PRIVATE_HOMEWORK_ROOT = tmp_path / "live" / "homework"
    settings.PRIVATE_ADMISSION_ROOT = tmp_path / "live" / "admission"
    sources = [(settings.MEDIA_ROOT, "photo.txt", b"photo"), (settings.PRIVATE_HOMEWORK_ROOT, "answer.txt", b"answer"), (settings.PRIVATE_ADMISSION_ROOT, "certificate.txt", b"certificate")]
    for root, name, content in sources:
        root.mkdir(parents=True)
        (root / name).write_bytes(content)
    archive = _dump_media(tmp_path, "synthetic")
    manifest = manifest_for(tmp_path, archive)
    target = tmp_path / "stage"
    result = restore_to_staging(manifest, target)
    assert result["files"] == 3
    assert (target / "media" / "photo.txt").read_bytes() == b"photo"
    assert (target / "private_homework_submissions" / "answer.txt").read_bytes() == b"answer"
    assert (target / "private_admission_documents" / "certificate.txt").read_bytes() == b"certificate"
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest, target)
    assert exc.value.code == "destination_exists"
    assert (settings.MEDIA_ROOT / "photo.txt").read_bytes() == b"photo"
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest, settings.MEDIA_ROOT / "new-folder")
    assert exc.value.code == "live_destination"


@pytest.mark.parametrize("name,kind", [("../escape.txt", "file"), ("media/../../escape.txt", "file"), ("media/link", "symlink"), ("media/hardlink", "hardlink"), ("media/C:evil.txt", "file"), ("media/CON.txt", "file"), ("media/trailing. ", "file"), ("unknown/file.txt", "file")])
def test_rejects_unsafe_archive_members_before_creating_destination(tmp_path, name, kind):
    archive = tmp_path / "unsafe.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo(name)
        if kind in ("symlink", "hardlink"):
            info.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
            info.linkname = "../../outside"
            tar.addfile(info)
        else:
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    target = tmp_path / "stage"
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest_for(tmp_path, archive), target)
    assert exc.value.code == "unsafe_member"
    assert not target.exists()


def test_duplicate_or_case_colliding_paths_are_rejected(tmp_path):
    archive = tmp_path / "duplicate.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in ("media/Example.txt", "media/example.txt"):
            info = tarfile.TarInfo(name)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    target = tmp_path / "stage"
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest_for(tmp_path, archive), target)
    assert exc.value.code == "unsafe_member"
    assert not target.exists()


def test_member_count_limit_is_checked_before_creating_destination(tmp_path, monkeypatch):
    from apps.core import media_restore
    monkeypatch.setattr(media_restore, "MAX_MEMBERS", 2)
    archive = tmp_path / "many.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for number in range(3):
            info = tarfile.TarInfo(f"media/{number}.txt")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
    target = tmp_path / "stage"
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest_for(tmp_path, archive), target)
    assert exc.value.code == "archive_too_large"
    assert not target.exists()


def test_refuses_corrupt_media_and_size_limit(tmp_path):
    archive = tmp_path / "media.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo("media/example.txt")
        info.size = 3
        tar.addfile(info, io.BytesIO(b"abc"))
    manifest = manifest_for(tmp_path, archive)
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest, tmp_path / "small", max_bytes=2)
    assert exc.value.code == "archive_too_large"
    archive.write_bytes(archive.read_bytes() + b"changed")
    with pytest.raises(BackupError) as exc:
        restore_to_staging(manifest, tmp_path / "corrupt")
    assert exc.value.code == "media_corrupt"


def test_management_command_stages_synthetic_archive(tmp_path, capsys):
    archive = tmp_path / "media.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        info = tarfile.TarInfo("media/a.txt")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    call_command("stage_media_restore", manifest=manifest_for(tmp_path, archive), into=tmp_path / "stage")
    assert (tmp_path / "stage" / "media" / "a.txt").read_bytes() == b"x"
    assert "Staged 1 files" in capsys.readouterr().out
