import tarfile

from apps.core.backup import _dump_media
from apps.homework.storage import PrivateHomeworkStorage


def test_private_submissions_are_not_in_public_media_and_are_backed_up(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.PRIVATE_HOMEWORK_ROOT = tmp_path / "private_homework_submissions"
    private = PrivateHomeworkStorage()
    assert private.location == str(tmp_path / "private_homework_submissions")
    file_path = tmp_path / "private_homework_submissions" / "homework_submissions" / "answer.txt"
    file_path.parent.mkdir(parents=True)
    file_path.write_text("example", encoding="utf-8")
    archive = _dump_media(tmp_path, "test")
    with tarfile.open(archive, "r:gz") as tar:
        assert "private_homework_submissions/homework_submissions/answer.txt" in tar.getnames()


def test_public_and_private_files_can_be_recovered_to_separate_staging_locations(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "source" / "media"
    settings.PRIVATE_HOMEWORK_ROOT = tmp_path / "source" / "private_homework_submissions"
    settings.PRIVATE_ADMISSION_ROOT = tmp_path / "source" / "private_admission_documents"
    public_file = settings.MEDIA_ROOT / "learners" / "photo.txt"
    private_file = settings.PRIVATE_HOMEWORK_ROOT / "homework_submissions" / "answer.txt"
    admission_file = settings.PRIVATE_ADMISSION_ROOT / "documents" / "certificate.pdf"
    public_file.parent.mkdir(parents=True)
    private_file.parent.mkdir(parents=True)
    admission_file.parent.mkdir(parents=True)
    public_file.write_bytes(b"synthetic public image")
    private_file.write_bytes(b"synthetic private submission")
    admission_file.write_bytes(b"synthetic admission document")

    archive = _dump_media(tmp_path, "recovery")
    staging = tmp_path / "isolated-recovery"
    public_target = staging / "media" / "learners" / "photo.txt"
    private_target = staging / "private_homework_submissions" / "homework_submissions" / "answer.txt"
    admission_target = staging / "private_admission_documents" / "documents" / "certificate.pdf"
    public_target.parent.mkdir(parents=True)
    private_target.parent.mkdir(parents=True)
    admission_target.parent.mkdir(parents=True)
    with tarfile.open(archive, "r:gz") as tar:
        # These exact known test members are copied into an empty staging tree;
        # do not use unrestricted extractall on an untrusted archive.
        for member, target in [
            ("media/learners/photo.txt", public_target),
            ("private_homework_submissions/homework_submissions/answer.txt", private_target),
            ("private_admission_documents/documents/certificate.pdf", admission_target),
        ]:
            source = tar.extractfile(member)
            assert source is not None
            target.write_bytes(source.read())
    assert public_target.read_bytes() == b"synthetic public image"
    assert private_target.read_bytes() == b"synthetic private submission"
    assert admission_target.read_bytes() == b"synthetic admission document"
    assert not (staging / "media" / "homework_submissions" / "answer.txt").exists()
