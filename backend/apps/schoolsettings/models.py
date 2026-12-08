"""
System settings — the data almost every other module reads.

Named `schoolsettings` rather than `settings` to avoid shadowing django.conf.settings.

Legacy notes (docs/MASTER_BLUEPRINT.md §6.2):
* MKS `sessions` held the academic YEAR only, as a varchar, with no dates.
* MKS had NO terms table at all. Terms existed solely as a hardcoded PHP array
  ['Term 1','Term 2','Term 3'] in admin/Endofterm.php:38, passed around as free
  text. Per owner decision OQ-2 there are 3 terms per year, the school sets the
  dates, and terms DRIVE BILLING — so AcademicTerm is a real entity here.
* MKS stored booleans as varchar 'yes'/'no' in 34 columns. All native here.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.fields import MoneyField  # noqa: F401  (used by later modules)
from apps.core.models import AuditedModel, TimeStampedModel


class SingletonModel(AuditedModel):
    """Exactly one row, always id=1."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # pragma: no cover - guarded by design
        raise ValidationError("This record cannot be deleted.")

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Currency(TimeStampedModel):
    """ISO currency. MKS ran multi-currency across 5 tables; the base entity lives here."""

    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=64)
    symbol = models.CharField(max_length=8)
    #: Minor units — 2 for USD/ZWL, 0 for JPY.
    decimal_places = models.PositiveSmallIntegerField(default=2)
    is_base = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)
        verbose_name_plural = "currencies"
        constraints = [
            models.UniqueConstraint(
                fields=("is_base",),
                condition=models.Q(is_base=True),
                name="uniq_single_base_currency",
            )
        ]

    def __str__(self):
        return self.code


class School(SingletonModel):
    name = models.CharField(max_length=200, default="MudhoTech Premium School")
    short_name = models.CharField(max_length=64, blank=True)
    #: Printed under the school name on certificates.
    motto = models.CharField(max_length=200, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    website = models.URLField(blank=True)
    logo = models.ImageField(upload_to="school/", null=True, blank=True)

    base_currency = models.ForeignKey(
        Currency, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    timezone_name = models.CharField(max_length=64, default="Africa/Harare")
    date_format = models.CharField(max_length=32, default="d/m/Y")

    class Meta:
        verbose_name = "school"

    def __str__(self):
        return self.name


class AcademicYear(AuditedModel):
    name = models.CharField(max_length=32, unique=True, help_text="e.g. 2026")
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ("-start_date",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="academicyear_end_after_start",
            ),
            models.UniqueConstraint(
                fields=("is_current",),
                condition=models.Q(is_current=True),
                name="uniq_single_current_academic_year",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End date must be after the start date."})
        # BR-SYS-003. Editing a year's dates must not leave its terms outside it.
        if self.pk and self.start_date and self.end_date:
            outside = self.terms.exclude(
                start_date__gte=self.start_date, end_date__lte=self.end_date
            )
            if outside.exists():
                names = ", ".join(term.name for term in outside)
                raise ValidationError(
                    {"end_date": f"{names} would fall outside the year. Move the term first."}
                )


class AcademicTerm(AuditedModel):
    """
    A billing-and-reporting period inside an academic year.

    Per OQ-2: three per year, school-set dates, and terms drive billing — every
    invoice will carry a term FK (Blueprint §6.5).
    """

    year = models.ForeignKey(
        AcademicYear, on_delete=models.CASCADE, related_name="terms"
    )
    name = models.CharField(max_length=32, help_text="e.g. Term 1")
    sequence = models.PositiveSmallIntegerField(help_text="1, 2 or 3")
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ("year__start_date", "sequence")
        constraints = [
            models.UniqueConstraint(
                fields=("year", "sequence"), name="uniq_term_sequence_per_year"
            ),
            models.UniqueConstraint(
                fields=("year", "name"), name="uniq_term_name_per_year"
            ),
            models.CheckConstraint(
                condition=models.Q(end_date__gt=models.F("start_date")),
                name="academicterm_end_after_start",
            ),
            models.UniqueConstraint(
                fields=("is_current",),
                condition=models.Q(is_current=True),
                name="uniq_single_current_academic_term",
            ),
        ]

    def __str__(self):
        return f"{self.year.name} {self.name}"

    def clean(self):
        errors = {}
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            errors["end_date"] = "End date must be after the start date."

        if self.year_id and self.start_date and self.end_date:
            # Terms must sit inside their year.
            if self.start_date < self.year.start_date or self.end_date > self.year.end_date:
                errors["start_date"] = "Term dates must fall inside the academic year."

            # And must not overlap a sibling term.
            clash = (
                AcademicTerm.objects.filter(year=self.year)
                .exclude(pk=self.pk)
                .filter(start_date__lte=self.end_date, end_date__gte=self.start_date)
            )
            if clash.exists():
                errors["start_date"] = "Term dates overlap another term in this year."

        if errors:
            raise ValidationError(errors)

    @property
    def is_active_now(self):
        today = timezone.localdate()
        return self.start_date <= today <= self.end_date


class GradeScale(AuditedModel):
    """A named set of grade bands, e.g. 'ZIMSEC O-Level'."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("is_default",),
                condition=models.Q(is_default=True),
                name="uniq_single_default_grade_scale",
            )
        ]

    def __str__(self):
        return self.name


class GradeBand(TimeStampedModel):
    """
    A percentage band mapping to a grade.

    BR-EXAM-001: MKS queried `grades` with mark_from <= mark <= mark_upto and took
    whatever row came back first — with no active filter and nothing preventing
    overlapping or gapped bands. Overlap is prevented here.
    """

    scale = models.ForeignKey(GradeScale, on_delete=models.CASCADE, related_name="bands")
    name = models.CharField(max_length=16, help_text="e.g. A")
    description = models.CharField(max_length=100, blank=True)
    mark_from = models.DecimalField(max_digits=6, decimal_places=2)
    mark_to = models.DecimalField(max_digits=6, decimal_places=2)
    points = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ("scale", "-mark_from")
        constraints = [
            models.UniqueConstraint(fields=("scale", "name"), name="uniq_band_per_scale"),
            models.CheckConstraint(
                condition=models.Q(mark_to__gte=models.F("mark_from")),
                name="gradeband_to_gte_from",
            ),
        ]

    def __str__(self):
        return f"{self.scale.name} {self.name}"

    def clean(self):
        if self.mark_from is None or self.mark_to is None:
            return
        if self.mark_to < self.mark_from:
            raise ValidationError({"mark_to": "Upper bound must be >= lower bound."})
        # BR-EXAM-001. Bands are percentages; one outside 0 to 100 never matches.
        if self.mark_from < 0 or self.mark_to > 100:
            raise ValidationError(
                {"mark_from": "A band must lie between 0 and 100 per cent."}
            )
        clash = (
            GradeBand.objects.filter(scale=self.scale)
            .exclude(pk=self.pk)
            .filter(mark_from__lte=self.mark_to, mark_to__gte=self.mark_from)
        )
        if clash.exists():
            raise ValidationError(
                {"mark_from": "This band overlaps another band in the same scale."}
            )


class NumberSequence(AuditedModel):
    """
    Document numbering — receipts, invoices, payslips.

    BR-BIL-002: MKS derived receipt numbers from `COUNT(*) + 1`, so deleting any
    deposit row made the next receipt collide with an existing one, and two
    concurrent payments could produce the same number. Here the counter is
    monotonic and allocated under a row lock.
    """

    key = models.SlugField(max_length=64, unique=True, help_text="e.g. fee_receipt")
    name = models.CharField(max_length=100)
    prefix = models.CharField(max_length=16, blank=True)
    padding = models.PositiveSmallIntegerField(default=6)
    next_value = models.PositiveBigIntegerField(default=1)

    class Meta:
        ordering = ("key",)

    def __str__(self):
        return self.key

    def peek(self):
        return f"{self.prefix}{str(self.next_value).zfill(self.padding)}"
