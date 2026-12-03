"""
The download centre over HTTP.

The list and the file agree because they consult the same service, and every
endpoint is permissioned — legacy's `user/Content.php` had no checks at all
across its seven methods.
"""

import pytest

from apps.downloads.models import Download, DownloadAccess

from .conftest import a_file

pytestmark = pytest.mark.django_db

BASE = "/api/v1/downloads"


def _titles(response):
    payload = response.json()
    rows = payload["results"] if isinstance(payload, dict) else payload
    return {row["title"] for row in rows}


# --------------------------------------------------------------- ★ the list


def test_a_learner_sees_only_what_was_shared_with_them(
    learner_client, public_file, teacher_file, grade4_file, grade5_file
):
    """★ BR-DWN-002. Grade 4, so: everyone's file and Grade 4's, nothing else."""
    response = learner_client.get(f"{BASE}/files/")

    assert response.status_code == 200
    assert _titles(response) == {"School calendar", "Grade 4 worksheet"}


def test_a_teacher_sees_the_staff_file(
    teacher_client, public_file, teacher_file, grade5_file
):
    response = teacher_client.get(f"{BASE}/files/")

    assert response.status_code == 200
    assert "Staff handbook" in _titles(response)


def test_an_administrator_sees_everything(
    admin_client, public_file, teacher_file, grade4_file, grade5_file
):
    response = admin_client.get(f"{BASE}/files/")

    assert response.status_code == 200
    assert len(_titles(response)) == 4


def test_someone_with_no_grant_is_refused(cashier_client, public_file):
    """`HasModulePermission` fails closed."""
    assert cashier_client.get(f"{BASE}/files/").status_code == 403


def test_an_anonymous_caller_is_refused(public_file):
    from rest_framework.test import APIClient

    response = APIClient().get(f"{BASE}/files/")
    assert response.status_code in (401, 403)
    assert "error" in response.data


# -------------------------------------------------------------- ★ the fetch


def test_fetching_a_shared_file(learner_client, public_file):
    """
    ★ Legacy's `download($file)` ignored its parameter, read the name from
    `$this->uri->segment(7)`, and checked nothing. Here the file is found by
    primary key and the caller is checked.
    """
    response = learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")

    assert response.status_code == 200
    assert response["Content-Disposition"].startswith("attachment")
    assert "calendar.pdf" in response["Content-Disposition"]

    public_file.refresh_from_db()
    assert public_file.download_count == 1
    assert DownloadAccess.objects.filter(download=public_file).count() == 1


def test_download_metadata_links_to_permission_checked_fetch(learner_client, public_file):
    response = learner_client.get(f"{BASE}/files/{public_file.pk}/")
    assert response.status_code == 200
    assert response.json()["file"].endswith(f"{BASE}/files/{public_file.pk}/fetch/")
    assert "/media/" not in response.json()["file"]


@pytest.mark.parametrize("error,expected_status,code", [
    (FileNotFoundError("missing"), 404, "file_missing"),
    (OSError("storage offline"), 503, "storage_unavailable"),
])
def test_unavailable_file_does_not_record_a_download(learner_client, public_file, monkeypatch, error, expected_status, code):
    def fail_open(*args, **kwargs):
        raise error

    monkeypatch.setattr(public_file.file.storage, "open", fail_open)
    response = learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")
    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == code
    public_file.refresh_from_db()
    assert public_file.download_count == 0
    assert not DownloadAccess.objects.filter(download=public_file).exists()


def test_fetching_a_file_not_shared_with_you(learner_client, teacher_file):
    """★ The headline fix: the guard is on the file, not only on the list."""
    response = learner_client.get(f"{BASE}/files/{teacher_file.pk}/fetch/")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_shared_with_you"
    assert DownloadAccess.objects.count() == 0


def test_fetching_another_class_file(learner_client, grade5_file):
    response = learner_client.get(f"{BASE}/files/{grade5_file.pk}/fetch/")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_shared_with_you"


def test_fetching_something_that_does_not_exist(learner_client):
    response = learner_client.get(f"{BASE}/files/999999/fetch/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_fetching_a_withdrawn_file(learner_client, public_file, admin_client):
    admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    response = learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")
    assert response.status_code == 403


def test_the_list_and_the_file_agree(
    learner_client, public_file, teacher_file, grade4_file, grade5_file
):
    """Everything the list offers can be fetched; nothing else can."""
    listed = {
        row["id"] for row in learner_client.get(f"{BASE}/files/").json()["results"]
    }
    for download in Download.objects.all():
        response = learner_client.get(f"{BASE}/files/{download.pk}/fetch/")
        expected = 200 if download.pk in listed else 403
        assert response.status_code == expected, download.title


# ------------------------------------------------------------ ★ the upload


def test_sharing_a_file(admin_client, study_material, teacher_role):
    response = admin_client.post(
        f"{BASE}/files/",
        {
            "title": "Term 3 syllabus",
            "category": study_material.pk,
            "file": a_file("syllabus.pdf"),
            "visibility": "roles",
            "roles": [teacher_role.pk],
        },
        format="multipart",
    )

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["visibility"] == "roles"
    assert body["original_name"] == "syllabus.pdf"
    assert body["shared_with_roles"] == [teacher_role.name]
    assert body["download_count"] == 0


def test_sharing_a_disallowed_file_type(admin_client, study_material):
    response = admin_client.post(
        f"{BASE}/files/",
        {
            "title": "A script",
            "category": study_material.pk,
            "file": a_file("shell.php"),
            "visibility": "everyone",
        },
        format="multipart",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "extension_not_allowed"
    assert Download.objects.count() == 0


def test_an_unknown_visibility_is_rejected(admin_client, study_material):
    """★ `visibility` is a defined choice, not a `varchar(10)` holding 'Yes'."""
    response = admin_client.post(
        f"{BASE}/files/",
        {
            "title": "Anything",
            "category": study_material.pk,
            "file": a_file(),
            "visibility": "Yes",
        },
        format="multipart",
    )

    assert response.status_code == 400
    assert "visibility" in response.json()["error"]["details"]


def test_a_role_share_with_no_roles_is_rejected(admin_client, study_material):
    response = admin_client.post(
        f"{BASE}/files/",
        {
            "title": "An unshared file",
            "category": study_material.pk,
            "file": a_file(),
            "visibility": "roles",
        },
        format="multipart",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "roles_required"


def test_an_unknown_category_is_rejected(admin_client):
    response = admin_client.post(
        f"{BASE}/files/",
        {
            "title": "Orphan",
            "category": 999999,
            "file": a_file(),
            "visibility": "everyone",
        },
        format="multipart",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_found"


def test_a_learner_cannot_share_a_file(learner_client, study_material):
    """A learner holds read-only on the centre."""
    response = learner_client.post(
        f"{BASE}/files/",
        {
            "title": "Homework, done",
            "category": study_material.pk,
            "file": a_file(),
            "visibility": "everyone",
        },
        format="multipart",
    )

    assert response.status_code == 403


# ----------------------------------------------------------- ★ withdrawing


def test_withdrawing_a_file(admin_client, public_file):
    response = admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert response.json()["is_available"] is False
    assert Download.objects.filter(pk=public_file.pk).exists()


def test_withdrawing_twice(admin_client, public_file):
    admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")
    response = admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_withdrawn"


def test_a_learner_cannot_withdraw_a_file(learner_client, public_file):
    response = learner_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    assert response.status_code == 403
    public_file.refresh_from_db()
    assert public_file.is_active


# ------------------------------------------------------------- categories


def test_listing_categories(admin_client, study_material, public_file):
    response = admin_client.get(f"{BASE}/categories/")

    assert response.status_code == 200
    row = response.json()["results"][0]
    assert row["name"] == "Study Material"
    assert row["download_count"] == 1


def test_creating_a_category(admin_client):
    response = admin_client.post(
        f"{BASE}/categories/", {"name": "Newsletters", "sequence": 20}
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Newsletters"


def test_a_category_with_files_cannot_be_deleted(
    admin_client, study_material, public_file
):
    response = admin_client.delete(f"{BASE}/categories/{study_material.pk}/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "category_has_downloads"


def test_an_empty_category_can_be_deleted(admin_client, study_material):
    response = admin_client.delete(f"{BASE}/categories/{study_material.pk}/")

    assert response.status_code == 204


# ---------------------------------------------------------------- reports


def test_the_usage_report(admin_client, learner_client, public_file):
    learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")

    response = admin_client.get(f"{BASE}/usage/")

    assert response.status_code == 200
    body = response.json()
    assert body["total_fetches"] == 1
    assert body["rows"][0]["title"] == "School calendar"
    assert body["rows"][0]["people"] == 1


def test_the_usage_report_as_csv(admin_client, learner_client, public_file):
    learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")

    response = admin_client.get(f"{BASE}/usage/?export=csv")

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    text = response.content.decode()
    assert "School calendar" in text
    assert "TOTAL" in text


def test_the_usage_report_rejects_a_bad_date(admin_client):
    response = admin_client.get(f"{BASE}/usage/?date_from=not-a-date")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_date"


def test_a_learner_cannot_read_the_usage_report(learner_client, public_file):
    """Who fetched what is not a learner's business."""
    assert learner_client.get(f"{BASE}/usage/").status_code == 403


def test_never_fetched(admin_client, learner_client, public_file, teacher_file):
    learner_client.get(f"{BASE}/files/{public_file.pk}/fetch/")

    response = admin_client.get(f"{BASE}/never-fetched/")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["rows"][0]["title"] == "Staff handbook"
    assert body["rows"][0]["days_since"] == 0


def test_never_fetched_as_csv(admin_client, public_file):
    response = admin_client.get(f"{BASE}/never-fetched/?export=csv")

    assert response.status_code == 200
    assert "School calendar" in response.content.decode()


def test_a_learner_cannot_read_never_fetched(learner_client, public_file):
    assert learner_client.get(f"{BASE}/never-fetched/").status_code == 403


# ------------------------------------------ the manager sees what readers do not


def test_a_manager_sees_withdrawn_files(admin_client, public_file, teacher_file):
    """
    The screen a manager withdraws a file from must keep showing it afterwards,
    or there is no way to see what was withdrawn.
    """
    admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    listed = _titles(admin_client.get(f"{BASE}/files/"))
    assert listed == {"School calendar", "Staff handbook"}

    offered = _titles(admin_client.get(f"{BASE}/files/?available=true"))
    assert offered == {"Staff handbook"}


def test_a_reader_never_sees_a_withdrawn_file(
    learner_client, admin_client, public_file, grade4_file
):
    """`available` is a manager's filter; it cannot widen what a reader sees."""
    admin_client.post(f"{BASE}/files/{public_file.pk}/withdraw/")

    for query in ("", "?available=true"):
        assert _titles(learner_client.get(f"{BASE}/files/{query}")) == {
            "Grade 4 worksheet"
        }
