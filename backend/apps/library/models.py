"""
The library — catalogue, membership, lending.

★ **The defining defect: `return_date` means two different things.**

When a book is issued, `Member::issue()` writes the **due date** into
`book_issues.return_date`. When it comes back, `Member::bookreturn()` writes the
**actual return date** into the same column:

    $data = array(
        'id'          => $id,
        'return_date' => $date,      // the day it came back
        'is_returned' => 1,
    );

So the moment a book is returned, **the date it was due is destroyed**. Nothing
in the system can then say whether it came back late, by how long, or how often
a borrower is late — and there are no fine fields anywhere, which is consistent:
overdue could not be computed, so it was never charged.

The rest:

* **`bookreturn()` has no permission check at all.** Any authenticated user can
  mark any loan returned.
* `Member::issue()` gates a *write* on `can_view`.
* `Bookissue_model::getAvailQuantity()` and `::checkAvailQuantity()` interpolate
  straight into SQL — `WHERE books.id=$id` — an injection.
* `books.available varchar(10) DEFAULT 'yes'` is a **stored** availability flag
  that duplicates what `qty` less outstanding loans already says, with nothing
  keeping the two in step.
* `books.is_active varchar(255) DEFAULT 'no'` — a boolean in a 255-character
  column, defaulting to *inactive*.
* `books.perunitcost float(10,2)` — BR-FIN-004 float money.
* `books.updated_at varchar(100)` beside a real `created_at timestamp`.
* `book_issues.is_returned int(11)` — a boolean as an integer.
* The membership table is called **`libarary_members`** — misspelled in
  production — and holds `member_type varchar(50)` plus `member_id int(11)`: a
  polymorphic key into either `students` or `staff`, which no constraint can
  protect.
"""

from datetime import timedelta
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class Book(SoftDeleteModel):
    """
    A title in the catalogue, with the number of copies the library holds.

    Availability is **derived** — copies less loans outstanding — never stored.
    Legacy kept `available varchar(10)` alongside `qty` and let them drift.
    """

    accession_no = models.CharField(max_length=50, unique=True, db_index=True)
    title = models.CharField(max_length=250, db_index=True)
    author = models.CharField(max_length=200, blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    isbn = models.CharField(max_length=20, blank=True, db_index=True)
    subject = models.ForeignKey(
        "academics.Subject",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="books",
    )
    rack = models.CharField(max_length=50, blank=True)
    published_on = models.DateField(null=True, blank=True)
    #: What one copy cost — used to charge a borrower who loses it.
    unit_cost = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    total_copies = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("title",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(total_copies__gte=1), name="book_has_a_copy"
            )
        ]
        indexes = [models.Index(fields=("is_active", "title"))]

    def __str__(self):
        return f"{self.accession_no} {self.title}"

    @property
    def copies_on_loan(self):
        return self.loans.filter(returned_on__isnull=True).count()

    @property
    def copies_available(self):
        return self.total_copies - self.copies_on_loan


class MemberStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    CLOSED = "closed", "Closed"


class LibraryMember(AuditedModel):
    """
    A borrower — a learner or a member of staff.

    Legacy's `libarary_members` (the misspelling is production's) stored
    `member_type varchar(50)` and `member_id int(11)`: a polymorphic key into
    two different tables that no foreign key could protect and no join could
    safely follow.

    Here there are two real nullable keys and a constraint that exactly one is
    set — so the database itself knows which kind of person this is.
    """

    card_no = models.CharField(max_length=50, unique=True, db_index=True)
    learner = models.OneToOneField(
        "learners.Learner",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="library_membership",
    )
    staff = models.OneToOneField(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="library_membership",
    )
    #: How many books this member may hold at once. Legacy had no limit at all.
    borrowing_limit = models.PositiveSmallIntegerField(default=3)
    joined_on = models.DateField()
    status = models.CharField(
        max_length=16, choices=MemberStatus.choices, default=MemberStatus.ACTIVE
    )
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("card_no",)
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(learner__isnull=False, staff__isnull=True)
                    | models.Q(learner__isnull=True, staff__isnull=False)
                ),
                name="member_is_a_learner_or_a_staff_member",
            )
        ]

    def __str__(self):
        return f"{self.card_no} — {self.name}"

    @property
    def name(self):
        if self.learner_id:
            return self.learner.full_name
        if self.staff_id:
            return self.staff.full_name
        return "—"

    @property
    def kind(self):
        return "learner" if self.learner_id else "staff"

    @property
    def books_on_loan(self):
        return self.loans.filter(returned_on__isnull=True).count()


class LibrarySettings(models.Model):
    """
    The library's lending rules.

    Legacy had none of these: the loan period was whatever date the librarian
    typed, there was no borrowing limit, and there were no fines — which follows
    from overdue being uncomputable once the due date was overwritten.
    """

    loan_period_days = models.PositiveSmallIntegerField(default=14)
    fine_per_day = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    #: A ceiling, so a book forgotten for a year does not generate an absurd bill.
    max_fine_per_loan = MoneyField(null=True, blank=True)
    renewals_allowed = models.PositiveSmallIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "library settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Library settings"


class Loan(AuditedModel):
    """
    One copy of one book, out with one member.

    ★ `due_on` and `returned_on` are **separate fields**. That is the whole
    point: legacy wrote the due date into `return_date` on issue and then
    overwrote it with the actual return date on return, destroying the only
    record of when the book had been due and making overdue unanswerable.

    `returned_on` being null *is* the definition of "on loan" — there is no
    `is_returned` flag to fall out of step with it.
    """

    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="loans")
    member = models.ForeignKey(
        LibraryMember, on_delete=models.PROTECT, related_name="loans"
    )
    issued_on = models.DateField(db_index=True)
    due_on = models.DateField(db_index=True)
    returned_on = models.DateField(null=True, blank=True, db_index=True)
    renewals = models.PositiveSmallIntegerField(default=0)

    #: Computed on return, from the days actually overdue.
    fine = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    fine_waived = models.BooleanField(default=False)
    #: Charged instead of a fine when the book does not come back.
    is_lost = models.BooleanField(default=False)
    note = models.CharField(max_length=250, blank=True)

    issued_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="loans_issued",
    )
    received_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="loans_received",
    )

    class Meta:
        ordering = ("-issued_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(due_on__gte=models.F("issued_on")),
                name="loan_due_on_or_after_issue",
            ),
            models.CheckConstraint(
                condition=models.Q(returned_on__isnull=True)
                | models.Q(returned_on__gte=models.F("issued_on")),
                name="loan_returned_on_or_after_issue",
            ),
        ]
        indexes = [
            models.Index(fields=("member", "returned_on")),
            models.Index(fields=("book", "returned_on")),
        ]

    def __str__(self):
        return f"{self.book_id} → {self.member_id}"

    @property
    def is_outstanding(self):
        return self.returned_on is None

    def days_overdue(self, as_of=None):
        """
        How late the book is — or was, which is the question legacy destroyed
        the data to answer.
        """
        from django.utils import timezone

        reference = self.returned_on or as_of or timezone.localdate()
        if reference <= self.due_on:
            return 0
        return (reference - self.due_on).days

    @property
    def is_overdue(self):
        return self.is_outstanding and self.days_overdue() > 0
