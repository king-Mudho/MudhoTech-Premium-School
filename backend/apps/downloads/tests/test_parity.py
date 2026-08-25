"""
Functional parity — Download Center.

Two defects define this module.

The first is that the access decision was a **case-sensitive string
comparison that worked only by collation accident**:

    -- schema
    `is_public` varchar(10) NOT NULL DEFAULT 'No'

    <!-- the form -->
    <input type="checkbox" value="Yes" name="visibility">

    // Content_model.php:63
    WHERE contents.is_public='yes'

The form posts `Yes`, the controller stores it verbatim, and the model tests
for `yes`. It matches only because MySQL's default `utf8_general_ci` is
case-insensitive — a single collation change would have silently hidden every
public download in the school.

The second is that **neither download endpoint checked anything**.
`admin/Content.php` carries 4 checks across 13 methods (with `index()`'s
commented out); `user/Content.php` carries **none across 7**. The admin
`download()` ignores its own parameter:

    public function download($file) {
        $filepath = "./uploads/school_content/material/" . $this->uri->segment(7);
        $data = file_get_contents($filepath);
        force_download($this->uri->segment(7), $data);
    }

Each test states the decision — Preserve, Improve or Deprecate — and proves the
decision, not the legacy behaviour.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.downloads.models import Download, DownloadAccess, Visibility
from apps.downloads.services import download_service
from apps.downloads.services.download_service import DownloadError

from .conftest import a_file

pytestmark = pytest.mark.django_db

BASE = "/api/v1/downloads"


# ------------------------------------------------- ★ the collation accident


def test_parity_visibility_is_a_choice_not_a_string_comparison(public_file):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    Legacy stored the access decision in `is_public varchar(10)`, wrote `'Yes'`
    into it from the form, and read it back with `WHERE contents.is_public='yes'`.
    The two spellings differ; the comparison matched only because MySQL's
    default collation is case-insensitive.

    Here visibility is a constrained choice on the column. There is no spelling
    to get wrong, and no comparison to be case-sensitive about.
    """
    assert public_file.visibility == Visibility.EVERYONE
    assert set(Visibility.values) == {"everyone", "roles", "classes"}

    field = Download._meta.get_field("visibility")
    assert field.choices, "visibility must be a constrained choice"

    from django.core.exceptions import ValidationError

    public_file.visibility = "Yes"
    with pytest.raises(ValidationError):
        public_file.full_clean()


def test_parity_a_forged_visibility_is_rejected_at_the_api(
    admin_client, study_material
):
    """
    ★ **Deprecate** MKS. The exact legacy value — `'Yes'` — is refused, and
    refused as malformed input (400), not as a state conflict.
    """
    response = admin_client.post(
        f"{BASE}/files/",
        {
            "title": "Legacy spelling",
            "category": study_material.pk,
            "file": a_file(),
            "visibility": "Yes",
        },
        format="multipart",
    )

    assert response.status_code == 400
    assert Download.objects.count() == 0


def test_parity_visibility_is_three_way_not_a_boolean(
    public_file, teacher_file, grade4_file
):
    """
    **Improve** MKS. Legacy had one bit — public or not — and a separate
    `content_type` string ("Assignment", "Study Material", "Syllabus", "Other")
    that carried no access meaning. Sharing with one class, or with staff only,
    could not be expressed at all.
    """
    assert public_file.visibility == Visibility.EVERYONE
    assert teacher_file.visibility == Visibility.ROLES
    assert grade4_file.visibility == Visibility.CLASSES

    assert teacher_file.shared_roles.count() == 1
    assert grade4_file.shared_class_sections.count() == 1


# ------------------------------------------------- ★ the unguarded download


def test_parity_a_file_is_fetched_by_key_not_by_uri_segment(
    learner_client, public_file
):
    """
    ★ **Deprecate** MKS — the second defect this module exists to fix.

    Legacy's `download($file)` ignored its own parameter and read the filename
    from `$this->uri->segment(7)`, concatenating it into a path with no
    sanitisation and no permission check of any kind. `user/Content.php` had no
    checks across any of its seven methods.

    Here the file is addressed by primary key. There is no endpoint anywhere in
    the module that accepts a filename.
    """
    response = learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")
    assert response.status_code == 200

    # No route takes a filename — the only detail route takes a pk.
    from apps.downloads.urls import router

    for url in router.urls:
        assert "filename" not in str(url.pattern)
        assert "file_name" not in str(url.pattern)


def test_parity_the_fetch_is_authorised(learner_client, teacher_file):
    """
    ★ **Deprecate** MKS. The staff handbook is not the learner's to take, and
    the refusal happens at the file, not merely by omission from a list.
    """
    response = learner_client.get(f"{BASE}/files/{teacher_file.pk}/fetch/")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_shared_with_you"


def test_parity_one_rule_serves_both_controllers(
    learner_client, learner_user, public_file, teacher_file, grade4_file, grade5_file
):
    """
    ★ **Deprecate** MKS. Legacy had two controllers with two different — and
    in `user/`'s case, absent — ideas of who could see what.

    Here `visible_to()` is the single decision point, and what the list offers
    is exactly what the file will hand over.
    """
    listed = {
        row["id"] for row in learner_client.get(f"{BASE}/files/").json()["results"]
    }
    for download in Download.objects.all():
        may = download_service.may_fetch(learner_user, download)
        assert may == (download.pk in listed), download.title


def test_parity_the_index_check_is_not_commented_out(cashier_client, public_file):
    """
    ★ **Deprecate** MKS. `admin/Content.php::index()` opened with its own
    permission check commented out:

        // if(!$this->rbac->hasPrivilege('upload_content','can_view')){
        //     access_denied();
        // }

    Here the check is the permission class, and it fails closed for anybody
    holding no grant on the module.
    """
    assert cashier_client.get(f"{BASE}/files/").status_code == 403
    assert cashier_client.get(f"{BASE}/usage/").status_code == 403


# ---------------------------------------------------------- ★ the upload


def test_parity_the_upload_is_judged_on_the_extension(study_material):
    """
    ★ **Deprecate** MKS. Legacy validated `$_FILES["file"]["type"]` — the MIME
    type the **browser** claimed — against a chain that listed
    `application/octet-stream` twice, which is what a browser sends when it
    cannot identify a file. Anything at all could be declared as such.

    Here the decision rests on the extension, and a forged content type buys
    nothing.
    """
    from django.core.files.uploadedfile import SimpleUploadedFile

    forged = SimpleUploadedFile(
        "shell.php", b"<?php ?>", content_type="application/octet-stream"
    )
    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Forged",
            category=study_material,
            file=forged,
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "extension_not_allowed"


def test_parity_there_is_an_upload_size_limit(study_material):
    """**Improve** MKS. Legacy had none, in a module whose whole purpose is
    to accept files from staff."""
    assert download_service.MAX_UPLOAD_BYTES == 25 * 1024 * 1024

    with pytest.raises(DownloadError) as exc:
        download_service.share(
            title="Enormous",
            category=study_material,
            file=a_file("big.pdf", size=download_service.MAX_UPLOAD_BYTES + 1),
            visibility=Visibility.EVERYONE,
        )
    assert exc.value.code == "file_too_large"


# --------------------------------------------------------- ★ the dead column


def test_parity_availability_is_derived_not_a_dead_string(study_material):
    """
    **Improve** MKS. Legacy's `contents.is_active varchar(255)` was written on
    insert and read by nothing — no query in the codebase filtered on it. A
    file, once shared, was shared forever.

    Here `is_active` is a real boolean and the dates are honoured.
    """
    from django.db import models

    assert isinstance(Download._meta.get_field("is_active"), models.BooleanField)

    expired = download_service.share(
        title="Last term",
        category=study_material,
        file=a_file(),
        visibility=Visibility.EVERYONE,
        available_until=timezone.localdate() - timedelta(days=1),
    )
    assert not expired.is_available
    assert expired not in list(download_service.visible_to(None))


def test_parity_withdrawing_keeps_the_record(admin_client, public_file):
    """
    **Improve** MKS. Legacy's delete removed the row. Withdrawing here stops
    the file being offered while keeping what was shared, by whom and when.
    """
    admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    public_file.refresh_from_db()
    assert not public_file.is_active
    assert Download.objects.filter(pk=public_file.pk).exists()
    assert public_file.uploaded_by_id is not None or public_file.created_at


# ------------------------------------------------------------- ★ the log


def test_parity_every_fetch_is_recorded(learner_client, public_file):
    """
    **Improve** MKS. Legacy's `download()` wrote no trace, so a school could not
    say who had taken a file, how often one was used, or whether anything in the
    centre was read at all.
    """
    assert DownloadAccess.objects.count() == 0

    learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")

    log = DownloadAccess.objects.get()
    assert log.download == public_file
    assert log.user is not None
    assert log.accessed_at is not None


def test_parity_a_refused_fetch_is_not_counted(learner_client, teacher_file):
    """A refusal is not a download."""
    learner_client.get(f"{BASE}/files/{teacher_file.pk}/fetch/")

    teacher_file.refresh_from_db()
    assert teacher_file.download_count == 0
    assert DownloadAccess.objects.count() == 0


# ------------------------------------------------------- ★ the legacy tables


def test_parity_the_legacy_tables_carry_no_data():
    """
    **Deprecate** MKS — recorded, not asserted against a live database.

    `contents` and `content_class_sections` are empty in the production dump
    examined during discovery: the download centre was built and never used.
    There is therefore no migration source and no parity baseline to measure
    against, which is why the tests above assert the recorded decision rather
    than replicating legacy behaviour.

    This is the fifth consecutive module in that position (Medical, Sport,
    Discipline, Certificates, Download Center), which matters for the
    data-migration estimate.
    """
    assert Download.objects.count() == 0
    assert DownloadAccess.objects.count() == 0
