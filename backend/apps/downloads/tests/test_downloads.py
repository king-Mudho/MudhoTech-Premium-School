"""
Sharing a file, and deciding who may fetch it.

Legacy's visibility decision was `is_public varchar(10)` holding `'Yes'` and
compared against `'yes'` — matching only because MySQL's default collation is
case-insensitive — and neither of its download endpoints checked anything.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.downloads.models import Download, DownloadAccess, Visibility
from apps.downloads.services import download_service
from apps.downloads.services.download_service import DownloadError

from .conftest import a_file

pytestmark = pytest.mark.django_db


# ------------------------------------------------------ ★ the visibility rule


def test_everyone_means_everyone_signed_in(
    public_file, learner_client, teacher_client, admin_client
):
    """
    ★ BR-DWN-001. Legacy expressed this as `is_public varchar(10)` holding
    `'Yes'`, compared against `'yes'`.
    """
    assert public_file.visibility == Visibility.EVERYONE

    from apps.accounts.models import User

    for username in ("dwn-lrn", "dwn-tch", "dwn-adm"):
        user = User.objects.get(username=username)
        assert download_service.may_fetch(user, public_file), username


def test_a_role_share_reaches_only_that_role(
    teacher_file, teacher_client, learner_user
):
    from apps.accounts.models import User

    teacher = User.objects.get(username="dwn-tch")
    assert download_service.may_fetch(teacher, teacher_file)
    assert not download_service.may_fetch(learner_user, teacher_file)


def test_a_class_share_reaches_only_that_class(
    grade4_file, grade5_file, learner_user, rudo
):
    """The learner is enrolled in Grade 4, not Grade 5."""
    assert download_service.may_fetch(learner_user, grade4_file)
    assert not download_service.may_fetch(learner_user, grade5_file)


def test_an_anonymous_caller_sees_nothing(public_file):
    from django.contrib.auth.models import AnonymousUser

    assert download_service.visible_to(AnonymousUser()).count() == 0


def test_the_administrator_sees_everything(
    admin_client, public_file, teacher_file, grade4_file, grade5_file
):
    from apps.accounts.models import User

    admin = User.objects.get(username="dwn-adm")
    assert download_service.visible_to(admin).count() == 4


def test_a_role_share_needs_roles(study_material):
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Nobody's file",
            category=study_material,
            file=a_file(),
            visibility=Visibility.ROLES,
        )
    assert exc.value.code == "roles_required"


def test_a_class_share_needs_class_sections(study_material):
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Nobody's file",
            category=study_material,
            file=a_file(),
            visibility=Visibility.CLASSES,
        )
    assert exc.value.code == "class_sections_required"


# --------------------------------------------------------------- availability


def test_a_future_download_is_not_offered(study_material, learner_user):
    """BR-DWN-003. Legacy had no notion of a date range."""
    download = download_service.share(
        title="Next term's reading list",
        category=study_material,
        file=a_file(),
        visibility=Visibility.EVERYONE,
        available_from=timezone.localdate() + timedelta(days=7),
    )
    assert not download.is_available
    assert not download_service.may_fetch(learner_user, download)


def test_an_expired_download_is_not_offered(study_material, learner_user):
    download = download_service.share(
        title="Last term's timetable",
        category=study_material,
        file=a_file(),
        visibility=Visibility.EVERYONE,
        available_until=timezone.localdate() - timedelta(days=1),
    )
    assert not download.is_available
    assert not download_service.may_fetch(learner_user, download)


def test_a_current_download_is_offered(study_material, learner_user):
    download = download_service.share(
        title="This term's timetable",
        category=study_material,
        file=a_file(),
        visibility=Visibility.EVERYONE,
        available_from=timezone.localdate() - timedelta(days=1),
        available_until=timezone.localdate() + timedelta(days=30),
    )
    assert download.is_available
    assert download_service.may_fetch(learner_user, download)


def test_until_cannot_precede_from(study_material):
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Backwards",
            category=study_material,
            file=a_file(),
            visibility=Visibility.EVERYONE,
            available_from=date(2026, 6, 1),
            available_until=date(2026, 5, 1),
        )
    assert exc.value.code == "until_before_from"


def test_withdrawing_stops_it_being_offered(public_file, learner_user):
    download_service.withdraw(download=public_file)
    public_file.refresh_from_db()

    assert not public_file.is_available
    assert not download_service.may_fetch(learner_user, public_file)
    assert Download.objects.filter(pk=public_file.pk).exists()


def test_a_download_cannot_be_withdrawn_twice(public_file):
    download_service.withdraw(download=public_file)
    with pytest.raises(DownloadError) as exc:
        download_service.withdraw(download=public_file)
    assert exc.value.code == "already_withdrawn"


# ------------------------------------------------------------ ★ the upload


def test_a_disallowed_extension_is_refused(study_material):
    """
    ★ BR-DWN-005. Legacy checked the **client-supplied** `$_FILES["type"]`
    against a chain that included `application/octet-stream` twice — the value a
    browser sends when it cannot identify a file.
    """
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="A script",
            category=study_material,
            file=a_file("shell.php"),
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "extension_not_allowed"


def test_a_forged_content_type_does_not_help(study_material):
    """The declared content type is not what the decision rests on."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    forged = SimpleUploadedFile(
        "shell.php", b"<?php ?>", content_type="application/pdf"
    )
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Forged",
            category=study_material,
            file=forged,
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "extension_not_allowed"


def test_a_file_with_no_extension_is_refused(study_material):
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Nameless",
            category=study_material,
            file=a_file("README"),
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "no_extension"


def test_an_oversized_file_is_refused(study_material):
    """Legacy had no size limit at all."""
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Enormous",
            category=study_material,
            file=a_file("big.pdf", size=download_service.MAX_UPLOAD_BYTES + 1),
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "file_too_large"


def test_the_extension_is_the_last_one(study_material):
    """`archive.tar.gz` is a `.gz`; `notes.pdf.php` is a `.php`."""
    assert download_service.extension_of("archive.tar.gz") == "gz"
    assert download_service.extension_of("notes.pdf.php") == "php"
    assert download_service.extension_of("NOTES.PDF") == "pdf"


def test_a_download_needs_a_title(study_material):
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="   ",
            category=study_material,
            file=a_file(),
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "title_required"


def test_the_original_name_and_size_are_kept(public_file):
    assert public_file.original_name == "calendar.pdf"
    assert public_file.size_bytes == 1024


# ------------------------------------------------------------ ★ the log


def test_a_fetch_is_recorded(public_file, learner_user):
    """
    ★ BR-DWN-004. Legacy's `download()` wrote no trace, so a school could not
    say who had taken a file or how often one was used.
    """
    assert DownloadAccess.objects.count() == 0

    download_service.record_fetch(download=public_file, user=learner_user)
    public_file.refresh_from_db()

    log = DownloadAccess.objects.get()
    assert log.user == learner_user
    assert log.download == public_file
    assert public_file.download_count == 1


def test_the_count_accumulates(public_file, learner_user):
    for _ in range(3):
        download_service.record_fetch(download=public_file, user=learner_user)
    public_file.refresh_from_db()

    assert public_file.download_count == 3
    assert DownloadAccess.objects.count() == 3


def test_the_log_survives_a_deleted_user(public_file, learner_user):
    download_service.record_fetch(download=public_file, user=learner_user)
    learner_user.delete()

    log = DownloadAccess.objects.get()
    assert log.user is None
    assert log.download == public_file


# ------------------------------------------------------------------- reports


def test_the_usage_report(public_file, teacher_file, learner_user):
    download_service.record_fetch(download=public_file, user=learner_user)
    download_service.record_fetch(download=public_file, user=learner_user)

    result = download_service.usage_report()
    row = next(r for r in result["rows"] if r["title"] == "School calendar")

    assert row["fetches"] == 2
    assert row["people"] == 1, "the same person twice is one person"
    assert result["total_fetches"] == 2


def test_the_usage_report_filters_by_date(public_file, learner_user):
    download_service.record_fetch(download=public_file, user=learner_user)

    today = timezone.localdate()
    assert download_service.usage_report(date_from=today)["total_fetches"] == 1
    assert (
        download_service.usage_report(
            date_from=today + timedelta(days=1)
        )["total_fetches"]
        == 0
    )


def test_never_fetched(public_file, teacher_file, learner_user):
    """Useful for pruning a centre nobody reads."""
    assert download_service.never_fetched()["total"] == 2

    download_service.record_fetch(download=public_file, user=learner_user)
    result = download_service.never_fetched()

    assert result["total"] == 1
    assert result["rows"][0]["title"] == "Staff handbook"


def test_a_withdrawn_file_leaves_never_fetched(public_file, teacher_file):
    download_service.withdraw(download=teacher_file)
    result = download_service.never_fetched()
    assert [row["title"] for row in result["rows"]] == ["School calendar"]
