"""
Download Center — files the school shares with learners, guardians and staff.

★ **The access-control decision is a case-sensitive string comparison that
works only by accident of collation.**

`contents.is_public varchar(10) DEFAULT 'No'` — whether a file is visible to
everyone is a text value. The form posts a capital Y:

    <input type="checkbox" value="Yes" name="visibility" …>

the controller stores it verbatim, and the student-side query tests it in
lowercase:

    … and contents.is_public='yes') or (classes.id = …

It matches only because MySQL's default `utf8_general_ci` collation is
case-insensitive. Declare that column with a binary or case-sensitive collation
— an entirely ordinary migration — and **every "available to all classes"
download silently disappears from the student view**, with no error anywhere.

★ **Neither download endpoint checks anything.**

`admin/Content.php` has 4 `hasPrivilege` calls across 13 methods, and
`user/Content.php` has **none across 7**. `download()` is unchecked in both, and
the admin one ignores its own parameter:

    public function download($file) {
        $filepath = "./uploads/school_content/material/" . $this->uri->segment(7);
        $data = file_get_contents($filepath);
        force_download($this->uri->segment(7), $data);
    }

`$file` is declared and never used; the filename comes from URI segment 7 and is
concatenated into a path with no sanitisation. This is the Download Center —
serving files is the whole of its job.

★ **`index()`'s permission check is commented out**, exactly as
`design_certificate`'s was in module 22:

    // if(!$this->rbac->hasPrivilege('upload_content','can_view')){
    //        access_denied();
    //        }

The rest:

* `Content_model::getListByCategoryforUser()` builds raw SQL with **three
  interpolated parameters** and no binding. Through its four call sites the
  category is a hardcoded literal and the class and section come from the
  database via the session, so it is **not reachable from request input** — but
  unlike module 18's dead `getClass()`, this one *is* called, so it is one
  careless caller away from being live.
* `contents.created_at varchar(100)` **and** `updated_at varchar(200)` — both
  dates as text, at different widths, sitting beside a real `date date NOT NULL`.
* `is_active varchar(255) DEFAULT 'no'` — a second text boolean in the same
  table, cased differently from `is_public`'s `'No'`.
* `class_id int(11)` (nullable) and `cls_sec_id int(10) NOT NULL` — two class
  references at different widths, neither a foreign key. `created_by int(11)` is
  a bare int too.
* `type varchar(50)` holds the four categories as free text, mirrored by four
  near-identical controller methods (`assignment()`, `studymaterial()`,
  `syllabus()`, `other()`).
* `content_for.role varchar(50)` names the audience by string, and its
  `user_id int(11)` is a bare int — yet `content_for` has a **real**
  `created_at timestamp` while `contents` has text ones, inconsistently within
  one feature.
* The upload validation trusts `$_FILES["type"]` — the **client-supplied** MIME
  type — and its allow-list includes `application/octet-stream` (listed twice),
  which is what a browser sends when it cannot identify a file. The extension
  allow-list is the only gate that means anything.
"""

from django.db import models

from apps.core.models import AuditedModel, SoftDeleteModel


class DownloadCategory(AuditedModel):
    """
    Assignment, study material, syllabus, other.

    Legacy held these as `contents.type varchar(50)` free text, with four
    near-identical controller methods hardcoding the four literals.
    """

    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=250, blank=True)
    sequence = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("sequence", "name")
        verbose_name_plural = "download categories"

    def __str__(self):
        return self.name


class Visibility(models.TextChoices):
    """
    ★ Who may fetch a file — a defined choice, not `varchar(10)` holding `'Yes'`
    and compared against `'yes'`.
    """

    #: Anyone signed in, whatever their role or class.
    EVERYONE = "everyone", "Everyone signed in"
    #: Only the roles listed on the download.
    ROLES = "roles", "Named roles only"
    #: Only learners in the class-sections listed on the download.
    CLASSES = "classes", "Named class-sections only"


class Download(SoftDeleteModel):
    """
    A file the school has shared.

    Soft-deleted: removing a shared file should not erase that it was shared.
    """

    title = models.CharField(max_length=200)
    category = models.ForeignKey(
        DownloadCategory, on_delete=models.PROTECT, related_name="downloads"
    )
    #: A real boolean decision, expressed as a choice rather than a string.
    visibility = models.CharField(
        max_length=10, choices=Visibility.choices, default=Visibility.ROLES
    )
    file = models.FileField(upload_to="downloads/%Y/%m/")
    #: Kept so a renamed upload still shows the name people were given.
    original_name = models.CharField(max_length=250, blank=True)
    size_bytes = models.PositiveBigIntegerField(default=0)
    content_type = models.CharField(max_length=100, blank=True)

    note = models.TextField(blank=True)
    #: When it stops being offered. Legacy had no notion of this.
    available_from = models.DateField(null=True, blank=True)
    available_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    #: A real key. Legacy had `created_by int(11)` with no foreign key.
    uploaded_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="downloads_uploaded",
    )
    #: Counted from the access log, but denormalised here for listing.
    download_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-created_at", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(available_until__isnull=True)
                | models.Q(available_from__isnull=True)
                | models.Q(available_until__gte=models.F("available_from")),
                name="download_until_not_before_from",
            )
        ]
        indexes = [models.Index(fields=("category", "is_active"))]

    def __str__(self):
        return self.title

    @property
    def is_available(self):
        """
        Whether it is being offered right now. Derived from the dates — legacy
        had `is_active varchar(255) DEFAULT 'no'` and nothing that read it.
        """
        from django.utils import timezone

        if not self.is_active:
            return False
        today = timezone.localdate()
        if self.available_from and self.available_from > today:
            return False
        if self.available_until and self.available_until < today:
            return False
        return True


class DownloadRole(AuditedModel):
    """
    A role a download is shared with.

    ★ Legacy's `content_for.role varchar(50)` named the role by string, so
    renaming a role detached everything shared with it.
    """

    download = models.ForeignKey(
        Download, on_delete=models.CASCADE, related_name="shared_roles"
    )
    role = models.ForeignKey(
        "accounts.Role", on_delete=models.CASCADE, related_name="downloads"
    )

    class Meta:
        ordering = ("download", "role__name")
        constraints = [
            models.UniqueConstraint(
                fields=("download", "role"), name="uniq_download_role"
            )
        ]

    def __str__(self):
        return f"{self.download_id} → {self.role_id}"


class DownloadClassSection(AuditedModel):
    """
    A class-section a download is shared with.

    Legacy had `class_id int(11)` and `cls_sec_id int(10) NOT NULL` on the
    content row — two class references, at different widths, neither a key, and
    only one of them ever populated.
    """

    download = models.ForeignKey(
        Download, on_delete=models.CASCADE, related_name="shared_class_sections"
    )
    class_section = models.ForeignKey(
        "academics.ClassSection", on_delete=models.CASCADE, related_name="downloads"
    )

    class Meta:
        ordering = ("download", "class_section")
        constraints = [
            models.UniqueConstraint(
                fields=("download", "class_section"),
                name="uniq_download_class_section",
            )
        ]

    def __str__(self):
        return f"{self.download_id} → {self.class_section_id}"


class DownloadAccess(models.Model):
    """
    Who fetched what, and when.

    Legacy recorded nothing: `download()` had no permission check and wrote no
    trace, so a school could not say who had taken a file or how often one was
    used.

    Append-only: rows are written by the service and never updated.
    """

    download = models.ForeignKey(
        Download, on_delete=models.CASCADE, related_name="accesses"
    )
    user = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="download_accesses",
    )
    accessed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-accessed_at",)
        indexes = [
            models.Index(fields=("download", "-accessed_at")),
            models.Index(fields=("user", "-accessed_at")),
        ]

    def __str__(self):
        return f"{self.user_id} → {self.download_id}"
