"""
Sport — sports, teams, and who plays for them.

★ **Not one `sport` or `teams` permission code is ever checked.**

Across the three controllers there are 17 `hasPrivilege` calls, and every single
one names another module's code:

| Code | Owner | Calls |
|---|---|---|
| `collect_fees` | Billing | 9 |
| `class` | Academics | 5 |
| `fees_statement` | Billing | 1 |
| `search_due_fees` | Billing | 1 |
| `search_fees_payment` | Billing | 1 |

The Blueprint recorded that `Teammember` "uses `collect_fees`". The sharper fact
is that **the sport module has no permission of its own anywhere** — the codes
`sport` and `teams` are never checked, by anything.

★ **`Teammember.php` is `Studentfee.php` copy-pasted.**

635 lines against 750, and **24 of its 27 method names are shared** with the
billing controller — `addstudentfee`, `deleteFee`, `deleteStudentDiscount`,
`deleteTransportFee`, `feesearch`, `geBalanceFee`, `getStuFeetypeBalance`,
`check_deposit`, `printFeesByGroupArray`… Only `sport_search()` and
`search_student_sport()` are its own.

And the copy did **not** degrade the permission checks — it reproduced them
faithfully, holes included. In *both* controllers these have no check at all:

* `addstudentfee()` — **the method that takes the money**
* `delete($id)`, `deleteStudentDiscount()`, `deleteTransportFee()`
* `reportbyclass()`, `printFeesByName()`, `printFeesByGroup()`,
  `printFeesByGroupArray()`, `addfeegroup()`

That is 15 of `Teammember`'s 27 methods unguarded. Because the defect was
duplicated rather than introduced, fixing one controller would have left the
other one open.

So this module does **not** rebuild any of it. A sport fee is a fee: Billing
(module 7) owns invoices, and module 18 established the pattern for a
per-learner charge landing on the learner's own invoice. Rebuilding
`Teammember`'s fee half here would recreate the parallel ledger that has now
been removed twice.

The rest:

* **Everything joins on `sportcode varchar(200)`** — a string. `teams.sportcode`
  and `student_sport.sportcode` both point at `sport.sportcode`, so renaming a
  code detaches every team and every membership. `student_sport.student_id
  varchar(100)` is the learner as a string too.
* `sport.team varchar(200)` states the sport-to-team relationship a **second**
  time, alongside the `teams` table that is already keyed by `sportcode`.
* `sport_categories` repeats `age_group` and `gender` from `sport`, and its
  `sport` column is a name string. One row exists in production:
  `(1, 'soccer', 'under 16', 'Male', 1)`.
* **`sport.across` and `sport.down`, both `varchar(200)`** — referenced nowhere
  in any controller or model. Dead columns.
* `teams.coachname varchar(200)` — the coach as a name string, not a key to
  staff.
* `date_captured` is `varchar(50)` on `sport`, `varchar(50)` on `teams` and
  `varchar(100)` on `student_sport` — the same field, three widths.
* `active int(11)` stands in for a boolean in all four tables.
* `sport`, `teams` and `student_sport` are **empty in the production data**.
"""

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class Sport(AuditedModel):
    """
    A sport the school offers.

    Legacy's `sport` row also carried `gender`, `age_group` and a single `team`
    string — all of which belong to a *team*, not to the sport. Football is
    football; the under-16 girls' side is a team.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} {self.name}"


class Gender(models.TextChoices):
    """Legacy stored this as `varchar(200)` on two tables, unconstrained."""

    ANY = "any", "Mixed"
    BOYS = "boys", "Boys"
    GIRLS = "girls", "Girls"


class Team(AuditedModel):
    """
    A side that plays a sport — "Under-16 Boys' Football".

    ★ The sport is a foreign key. Legacy joined `teams` to `sport` on
    `sportcode varchar(200)`, so renaming a code silently detached every team.
    """

    sport = models.ForeignKey(Sport, on_delete=models.PROTECT, related_name="teams")
    name = models.CharField(max_length=150)
    #: Belongs here, not on the sport.
    age_group = models.CharField(max_length=32, blank=True)
    gender = models.CharField(max_length=8, choices=Gender.choices, default=Gender.ANY)
    #: The coach as a real person. Legacy had `coachname varchar(200)`.
    coach = models.ForeignKey(
        "staff.StaffProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="teams_coached",
    )
    academic_year = models.ForeignKey(
        "schoolsettings.AcademicYear",
        on_delete=models.PROTECT,
        related_name="sport_teams",
    )
    venue = models.CharField(max_length=200, blank=True)
    #: What it costs to play for a season. Charged onto the learner's fee
    #: invoice — there is no sport fee ledger.
    fee = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    #: Nothing stops a squad growing, unless the school sets a limit.
    max_players = models.PositiveIntegerField(default=0)
    description = models.CharField(max_length=400, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("sport__code", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("sport", "name", "academic_year"),
                name="uniq_team_per_sport_and_year",
            )
        ]
        indexes = [models.Index(fields=("sport", "is_active"))]

    def __str__(self):
        return f"{self.sport.name} — {self.name}"

    @property
    def label(self):
        return str(self)


class TeamMembership(SoftDeleteModel):
    """
    A learner playing for a team, between two dates.

    ★ Legacy's `student_sport` held `sportcode varchar(100)` and
    `student_id varchar(100)` — two strings and an `active int(11)`, with no
    team, no dates and no history. A learner who left a squad and one who had
    never joined looked identical once `active` was flipped.
    """

    learner = models.ForeignKey(
        "learners.Learner", on_delete=models.PROTECT, related_name="team_memberships"
    )
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="memberships")
    #: Copied when the learner joins, so a later change to the team's fee cannot
    #: restate what they were charged — the same rule as a transport fare.
    fee = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    position = models.CharField(max_length=64, blank=True)
    joined_on = models.DateField(db_index=True)
    left_on = models.DateField(null=True, blank=True, db_index=True)
    leave_reason = models.CharField(max_length=250, blank=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("-joined_on", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(left_on__isnull=True)
                | models.Q(left_on__gte=models.F("joined_on")),
                name="left_not_before_joined",
            )
        ]
        indexes = [
            models.Index(fields=("team", "left_on")),
            models.Index(fields=("learner", "left_on")),
        ]

    def __str__(self):
        return f"{self.learner_id} in {self.team_id}"

    @property
    def is_current(self):
        """Still in the squad. Derived from the dates — there is no flag."""
        return self.left_on is None


class SportCharge(AuditedModel):
    """
    A season's team fee, raised onto the learner's fee invoice.

    ★ There is no sport fee ledger, and deliberately so. `Teammember.php` was
    `Studentfee.php` copy-pasted — a **second** implementation of fee
    collection, carrying the same unguarded `addstudentfee()`. Billing owns
    invoices; this records that the fee was billed and points at the line that
    carries it.
    """

    membership = models.ForeignKey(
        TeamMembership, on_delete=models.PROTECT, related_name="charges"
    )
    term = models.ForeignKey(
        "schoolsettings.AcademicTerm",
        on_delete=models.PROTECT,
        related_name="sport_charges",
    )
    invoice_line = models.OneToOneField(
        "billing.InvoiceLine", on_delete=models.PROTECT, related_name="sport_charge"
    )
    amount = MoneyField(validators=[MinValueValidator(ZERO)])

    class Meta:
        ordering = ("-term__start_date", "-id")
        constraints = [
            models.UniqueConstraint(
                fields=("membership", "term"), name="uniq_sport_charge_per_term"
            )
        ]

    def __str__(self):
        return f"{self.membership_id} · {self.term_id}"
