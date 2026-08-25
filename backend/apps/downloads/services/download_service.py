"""
Sharing a file, and deciding who may fetch it.

Legacy's visibility decision was `is_public varchar(10)` holding `'Yes'` and
compared against `'yes'`, and its two download endpoints checked nothing at all.

BR-DWN-001  Visibility is a defined choice, not a string comparison.
BR-DWN-002  Who may fetch a file is decided in one place, on the server.
BR-DWN-003  A download that is not yet available, or has expired, is not offered.
BR-DWN-004  Every fetch is recorded.
BR-DWN-005  An upload is accepted on its extension and its size, not on the
            content type the browser claimed.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from apps.downloads.models import (
    Download,
    DownloadAccess,
    DownloadClassSection,
    DownloadRole,
    Visibility,
)

#: What may be uploaded. Legacy's allow-list plus the client-declared MIME chain
#: that `application/octet-stream` walked straight through.
ALLOWED_EXTENSIONS = {
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "txt", "csv", "rtf", "odt", "ods",
    "jpg", "jpeg", "png", "gif", "webp",
    "zip", "rar", "7z",
}

#: 25 MB. Legacy had no size limit at all.
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class DownloadError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def extension_of(filename) -> str:
    """The last extension, lower-cased. Legacy used `end(explode('.', $name))`."""
    if "." not in filename:
        return ""
    return filename.rsplit(".", 1)[-1].lower()


def validate_upload(*, filename, size_bytes):
    """
    ★ BR-DWN-005.

    Legacy checked `$_FILES["file"]["type"]` — the **client-supplied** MIME type
    — against a chain that included `application/octet-stream` twice, which is
    exactly what a browser sends when it cannot identify a file. The extension
    allow-list was the only gate that meant anything, and there was no size
    limit at all.
    """
    extension = extension_of(filename)
    if not extension:
        raise DownloadError(
            "no_extension", f"{filename} has no file extension."
        )
    if extension not in ALLOWED_EXTENSIONS:
        raise DownloadError(
            "extension_not_allowed",
            f".{extension} files cannot be shared. Allowed: "
            f"{', '.join('.' + e for e in sorted(ALLOWED_EXTENSIONS))}.",
        )
    if size_bytes > MAX_UPLOAD_BYTES:
        megabytes = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise DownloadError(
            "file_too_large", f"Files must be {megabytes} MB or smaller."
        )
    return extension


@transaction.atomic
def share(
    *,
    title,
    category,
    file,
    visibility=Visibility.ROLES,
    roles=None,
    class_sections=None,
    note="",
    available_from=None,
    available_until=None,
    user=None,
) -> Download:
    """
    Put a file in the download centre.

    ★ BR-DWN-001 — `visibility` is a choice. Legacy stored `'Yes'` in a
    `varchar(10)` and compared it against `'yes'`.
    """
    if not title.strip():
        raise DownloadError("title_required", "A download needs a title.")

    filename = getattr(file, "name", "") or ""
    size_bytes = getattr(file, "size", 0) or 0
    validate_upload(filename=filename, size_bytes=size_bytes)

    if available_from and available_until and available_until < available_from:
        raise DownloadError(
            "until_before_from",
            "A download cannot stop being offered before it starts.",
        )

    roles = list(roles or [])
    class_sections = list(class_sections or [])
    if visibility == Visibility.ROLES and not roles:
        raise DownloadError(
            "roles_required",
            "Say which roles may see this, or make it available to everyone.",
        )
    if visibility == Visibility.CLASSES and not class_sections:
        raise DownloadError(
            "class_sections_required",
            "Say which class-sections may see this, or widen the visibility.",
        )

    download = Download.objects.create(
        title=title.strip(),
        category=category,
        visibility=visibility,
        file=file,
        original_name=filename[:250],
        size_bytes=size_bytes,
        content_type=getattr(file, "content_type", "") or "",
        note=note,
        available_from=available_from,
        available_until=available_until,
        uploaded_by=user,
        created_by=user,
        updated_by=user,
    )

    DownloadRole.objects.bulk_create(
        [
            DownloadRole(download=download, role=role, created_by=user, updated_by=user)
            for role in roles
        ]
    )
    DownloadClassSection.objects.bulk_create(
        [
            DownloadClassSection(
                download=download,
                class_section=section,
                created_by=user,
                updated_by=user,
            )
            for section in class_sections
        ]
    )
    return download


def manages_centre(user) -> bool:
    """Whether this person administers the centre rather than merely reading it."""
    return bool(
        getattr(user, "is_authenticated", False)
        and (
            user.is_superuser
            or user.has_module_action("downloads.content", "change")
        )
    )


def visible_to(user, *, category=None, as_of=None, include_unavailable=False):
    """
    ★ BR-DWN-002. The one place that decides what somebody may see.

    Legacy spread this across a raw SQL string in the model, a commented-out
    permission check in the controller, and a case-sensitive comparison against
    a `varchar(10)`. There were also two separate controllers — `admin/` and
    `user/` — each with their own idea of the rules.

    `include_unavailable` widens the answer for somebody who administers the
    centre, so that a withdrawn or not-yet-open file still appears in the screen
    they manage it from. It does nothing for anybody else: a file that is not
    being offered is never offered to a reader.
    """
    as_of = as_of or timezone.localdate()
    manages = manages_centre(user)

    queryset = Download.objects.all()
    if not (manages and include_unavailable):
        queryset = queryset.filter(is_active=True).filter(
            Q(available_from__isnull=True) | Q(available_from__lte=as_of)
        ).filter(Q(available_until__isnull=True) | Q(available_until__gte=as_of))

    if category is not None:
        queryset = queryset.filter(category=category)

    if not getattr(user, "is_authenticated", False):
        return queryset.none()

    # Somebody who administers the centre sees everything in it.
    if manages:
        return queryset.select_related("category").distinct()

    role_ids = list(user.roles.values_list("id", flat=True))
    conditions = Q(visibility=Visibility.EVERYONE) | Q(
        visibility=Visibility.ROLES, shared_roles__role_id__in=role_ids
    )

    learner = getattr(user, "learner_profile", None)
    if learner is not None:
        section_ids = list(
            learner.enrolments.values_list("class_section_id", flat=True)
        )
        conditions |= Q(
            visibility=Visibility.CLASSES,
            shared_class_sections__class_section_id__in=section_ids,
        )

    return queryset.filter(conditions).select_related("category").distinct()


def may_fetch(user, download, *, as_of=None) -> bool:
    """Whether this person may take this file, right now."""
    return visible_to(user, as_of=as_of).filter(pk=download.pk).exists()


@transaction.atomic
def record_fetch(*, download, user):
    """
    BR-DWN-004. Note that the file was taken.

    Legacy's `download()` had no permission check and wrote no trace, so a
    school could not say who had taken a file or how often one was used.
    """
    DownloadAccess.objects.create(
        download=download,
        user=user if getattr(user, "is_authenticated", False) else None,
    )
    Download.objects.filter(pk=download.pk).update(
        download_count=F("download_count") + 1
    )
    download.refresh_from_db(fields=["download_count"])
    return download


@transaction.atomic
def withdraw(*, download, user=None) -> Download:
    """
    Stop offering a file without destroying the record that it was shared.
    """
    if not download.is_active:
        raise DownloadError("already_withdrawn", f"{download.title} is not offered.")

    download.is_active = False
    download.updated_by = user
    download.save(update_fields=["is_active", "updated_by", "updated_at"])
    return download


# ------------------------------------------------------------------- reports


def usage_report(*, category=None, date_from=None, date_to=None):
    """
    What is being downloaded, and how much.

    Legacy recorded nothing, so this could not be asked at all.
    """
    downloads = Download.objects.select_related("category", "uploaded_by")
    if category is not None:
        downloads = downloads.filter(category=category)

    accesses = DownloadAccess.objects.all()
    if date_from:
        accesses = accesses.filter(accessed_at__date__gte=date_from)
    if date_to:
        accesses = accesses.filter(accessed_at__date__lte=date_to)

    downloads = downloads.annotate(
        fetches=Count("accesses", filter=Q(accesses__in=accesses), distinct=True),
        people=Count(
            "accesses__user", filter=Q(accesses__in=accesses), distinct=True
        ),
    )

    rows = [
        {
            "download": download.pk,
            "title": download.title,
            "category": download.category.name,
            "visibility": download.visibility,
            "visibility_display": download.get_visibility_display(),
            "size_bytes": download.size_bytes,
            "uploaded_by": (
                download.uploaded_by.get_username() if download.uploaded_by_id else ""
            ),
            "shared_on": download.created_at.date(),
            "fetches": download.fetches,
            "people": download.people,
            "is_available": download.is_available,
        }
        for download in downloads.order_by("-created_at", "-id")
    ]

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": len(rows),
        "total_fetches": sum(row["fetches"] for row in rows),
    }


def never_fetched(*, category=None):
    """
    Files nobody has taken. Useful for pruning a centre nobody reads.
    """
    downloads = Download.objects.filter(is_active=True).annotate(
        fetches=Count("accesses")
    ).filter(fetches=0)
    if category is not None:
        downloads = downloads.filter(category=category)

    return {
        "rows": [
            {
                "download": download.pk,
                "title": download.title,
                "category": download.category.name,
                "shared_on": download.created_at.date(),
                "days_since": (timezone.localdate() - download.created_at.date()).days,
            }
            for download in downloads.select_related("category").order_by("created_at")
        ],
        "total": downloads.count(),
    }
