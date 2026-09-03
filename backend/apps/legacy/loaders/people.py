"""
Learners, their guardians, and staff.

The two things this loader refuses to do are worth stating up front:

**No password is ever carried across.** `users.password` is `varchar(50)` and
holds the password in plain text — 1,613 of them in one backup sitting in this
repository. Migrating them would move a breach rather than fix one. Every
migrated account arrives with an unusable password and has to go through
password reset.

**No guardian is invented.** Legacy keeps father, mother and guardian as thirty
columns *on the learner row*, so a family with three children has the same
parent typed in three times, with three spellings. They are matched on name and
phone and collapsed into one `Guardian` where they clearly agree, and left
separate where they do not. Merging on a fuzzy guess would attach the wrong
parent to a child.
"""

from __future__ import annotations

from django.utils import timezone

from apps.accounts.models import User, UserType
from apps.learners.models import (
    Gender as LearnerGender,
    Guardian,
    GuardianRelationship,
    House,
    Learner,
    LearnerGuardian,
)
from apps.staff.models import (
    ContractType,
    Gender as StaffGender,
    MaritalStatus,
    StaffProfile,
)

from .. import coercion
from ..context import MigrationContext
from ..models import Outcome, Severity
from ..registry import register

_LEARNER_GENDER = {
    "male": LearnerGender.MALE, "m": LearnerGender.MALE, "boy": LearnerGender.MALE,
    "female": LearnerGender.FEMALE, "f": LearnerGender.FEMALE, "girl": LearnerGender.FEMALE,
}

_STAFF_GENDER = {
    "male": StaffGender.MALE, "m": StaffGender.MALE,
    "female": StaffGender.FEMALE, "f": StaffGender.FEMALE,
}

#: Legacy's marital status is free text. "Divorced" has no home in the rebuilt
#: choices, so it maps to SEPARATED rather than being dropped — the two are the
#: same fact for every purpose this system has (next of kin, tax band).
_MARITAL = {
    "single": MaritalStatus.SINGLE,
    "married": MaritalStatus.MARRIED,
    "widowed": MaritalStatus.WIDOWED,
    "widow": MaritalStatus.WIDOWED,
    "separated": MaritalStatus.SEPARATED,
    "divorced": MaritalStatus.SEPARATED,
}

_CONTRACT = {
    "permanent": ContractType.PERMANENT,
    "full time": ContractType.PERMANENT,
    "fulltime": ContractType.PERMANENT,
    "contract": ContractType.CONTRACT,
    "temporary": ContractType.CONTRACT,
    "casual": ContractType.CASUAL,
    "part time": ContractType.CASUAL,
    "parttime": ContractType.CASUAL,
    "probation": ContractType.PROBATION,
}

#: The three guardian shapes legacy holds on the learner row.
_GUARDIAN_SLOTS = (
    ("father", GuardianRelationship.FATHER),
    ("mother", GuardianRelationship.MOTHER),
    ("guardian", GuardianRelationship.GUARDIAN),
)


@register(
    "people",
    depends_on=("reference",),
    legacy_tables=("students", "school_houses", "staff"),
    description="Learners, guardians and staff. No passwords, ever.",
)
def load_people(ctx: MigrationContext) -> None:
    _houses(ctx)
    _learners(ctx)
    _staff(ctx)


def _houses(ctx: MigrationContext) -> None:
    table = "school_houses"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("house_name"), limit=100)
        if not name:
            ctx.record(table, pk, "learners.House", Outcome.SKIPPED, "No name.")
            continue
        house, created = House.objects.get_or_create(
            name=name,
            defaults={"description": coercion.text(row.get("description"), limit=400)},
        )
        ctx.remember(table, pk, house)
        ctx.record(table, pk, house, Outcome.CREATED if created else Outcome.UNCHANGED)


# ------------------------------------------------------------------ learners


def _learners(ctx: MigrationContext) -> None:
    table = "students"
    #: Guardians already built this run, keyed on (lowered name, digits of phone).
    guardian_index: dict[tuple[str, str], Guardian] = {}

    for row in ctx.rows(table):
        pk = row["id"]
        existing_pk = ctx.already_migrated(table, pk, Learner)
        if existing_pk:
            ctx.remember(table, pk, Learner.all_objects.get(pk=existing_pk))
            ctx.record(table, pk, "learners.Learner", Outcome.UNCHANGED)
            continue

        admission_no = coercion.text(row.get("admission_no"), limit=64)
        first_name = coercion.text(row.get("firstname"), limit=100)
        last_name = coercion.text(row.get("lastname"), limit=100)

        if not admission_no:
            # The admission number is the learner's identity across the whole
            # system — fees, results, receipts. Inventing one would let the same
            # child be migrated twice on a re-run.
            ctx.issue(Severity.BLOCKER, "missing_admission_no", table, pk, "admission_no")
            ctx.record(table, pk, "learners.Learner", Outcome.SKIPPED,
                       "No admission number.")
            continue
        if not first_name and not last_name:
            ctx.issue(Severity.BLOCKER, "nameless_learner", table, pk, "firstname")
            ctx.record(table, pk, "learners.Learner", Outcome.SKIPPED, "No name.")
            continue

        if Learner.all_objects.filter(admission_no=admission_no).exists():
            ctx.issue(
                Severity.BLOCKER, "duplicate_admission_no", table, pk, "admission_no",
                f"{admission_no!r} is already taken. Legacy has no unique index on it.",
            )
            ctx.record(table, pk, "learners.Learner", Outcome.SKIPPED,
                       "Admission number already used.")
            continue

        gender_raw = coercion.text(row.get("gender")).lower()
        gender = _LEARNER_GENDER.get(gender_raw, "")
        if gender_raw and not gender:
            ctx.issue(Severity.NOTICE, "unknown_gender", table, pk, "gender",
                      f"{gender_raw!r} is not male or female; left unset.")

        admitted = ctx.coerce(
            coercion.legacy_date, row.get("admission_date"),
            table=table, pk=pk, field_name="admission_date",
            default=timezone.localdate(),
        )

        learner = Learner.objects.create(
            admission_no=admission_no,
            first_name=first_name or last_name,
            last_name=last_name if first_name else "",
            date_of_birth=ctx.coerce(
                coercion.legacy_date, row.get("dob"),
                table=table, pk=pk, field_name="dob", default=None,
            ),
            gender=gender,
            admitted_on=admitted or timezone.localdate(),
            category_id=ctx.resolve("categories", row.get("category_id")),
            house_id=ctx.resolve("school_houses", row.get("school_house_id")),
            phone=coercion.text(row.get("mobileno"), limit=30),
            email=_email(ctx, row.get("email"), table, pk, "email"),
            blood_group=coercion.text(row.get("blood_group"), limit=8),
            religion=coercion.text(row.get("religion"), limit=100),
            current_address=coercion.text(row.get("current_address")),
            permanent_address=coercion.text(row.get("permanent_address")),
            previous_school=coercion.text(row.get("previous_school")),
            note=coercion.text(row.get("note"), limit=250),
            # `students.is_active` is only written when a learner is disabled,
            # so an empty value means active.
            is_active=ctx.coerce(
                coercion.legacy_bool, row.get("is_active"),
                table=table, pk=pk, field_name="is_active", default=True,
            ),
            deactivated_on=ctx.coerce(
                coercion.legacy_date, row.get("disable_at"),
                table=table, pk=pk, field_name="disable_at", default=None,
            ),
        )
        ctx.remember(table, pk, learner)
        ctx.record(table, pk, learner, Outcome.CREATED)
        _attach_guardians(ctx, row, learner, guardian_index)


def _email(ctx: MigrationContext, raw, table, pk, field) -> str:
    """
    An email, or nothing.

    Legacy's column is `varchar(100)` with no validation, and holds "na", "0",
    phone numbers and the word "email". Anything without an `@` is dropped — a
    rejected value here would fail the new model's validation anyway, and a bad
    address on a parent record is worse than none when the system sends fee
    reminders.
    """
    value = coercion.text(raw, limit=254)
    if not value:
        return ""
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        ctx.issue(Severity.NOTICE, "unusable_email", table, pk, field,
                  f"{value!r} is not an email address; dropped.")
        return ""
    return value


def _attach_guardians(ctx, row, learner, index) -> None:
    """
    Build up to three guardians from the learner row's thirty parent columns.

    `students.guardian_is` names which of the three the school treats as the
    contact, so that one is marked primary. When it names a slot that was never
    filled in, the first guardian found is used instead and the substitution is
    recorded.
    """
    table = "students"
    pk = row["id"]
    preferred = coercion.text(row.get("guardian_is")).lower()
    attached: list[tuple[str, LearnerGuardian]] = []

    for slot, relationship in _GUARDIAN_SLOTS:
        name = coercion.text(row.get(f"{slot}_name"), limit=200)
        if not name:
            continue
        phone = coercion.text(row.get(f"{slot}_phone"), limit=30)
        key = (name.lower(), "".join(c for c in phone if c.isdigit()))

        guardian = index.get(key)
        if guardian is None:
            first, _, last = name.partition(" ")
            guardian = Guardian.objects.create(
                first_name=first[:100],
                last_name=last[:100],
                phone=phone,
                email=_email(ctx, row.get(f"{slot}_email"), table, pk, f"{slot}_email"),
                occupation=coercion.text(row.get(f"{slot}_occupation"), limit=150),
                address=coercion.text(row.get("guardian_address")),
            )
            index[key] = guardian
            ctx.record(f"students.{slot}", pk, guardian, Outcome.CREATED)

        if any(link.guardian_id == guardian.pk for _, link in attached):
            # The same person typed into two of the three slots — a single
            # parent entered as both mother and guardian, which is the common
            # shape in this data. One human, one link.
            ctx.issue(
                Severity.NOTICE, "guardian_in_two_slots", table, pk, f"{slot}_name",
                f"{name!r} is already attached to this learner from another "
                f"slot; the {slot} link is not duplicated.",
            )
            continue

        link = LearnerGuardian.objects.create(
            learner=learner,
            guardian=guardian,
            relationship=(
                relationship
                if slot != "guardian"
                else _relationship(row.get("guardian_relation"))
            ),
        )
        attached.append((slot, link))

    if not attached:
        ctx.issue(Severity.NOTICE, "learner_without_guardian", table, pk,
                  detail="No father, mother or guardian name on the row.")
        return

    chosen = next((link for slot, link in attached if slot == preferred), None)
    if chosen is None:
        chosen = attached[0][1]
        if preferred:
            ctx.issue(
                Severity.NOTICE, "guardian_is_unfilled", table, pk, "guardian_is",
                f"names {preferred!r}, which has no name on the row; "
                f"{attached[0][0]} marked primary instead.",
            )
    LearnerGuardian.objects.filter(pk=chosen.pk).update(is_primary=True)
    learner.guardians.set(g.guardian for _, g in attached)


def _relationship(raw) -> str:
    value = coercion.text(raw).lower()
    for choice in GuardianRelationship.values:
        if value == choice:
            return choice
    return GuardianRelationship.GUARDIAN


# --------------------------------------------------------------------- staff


def _staff(ctx: MigrationContext) -> None:
    table = "staff"
    for row in ctx.rows(table):
        pk = row["id"]
        existing_pk = ctx.already_migrated(table, pk, StaffProfile)
        if existing_pk:
            ctx.remember(table, pk, StaffProfile.all_objects.get(pk=existing_pk))
            ctx.record(table, pk, "staff.StaffProfile", Outcome.UNCHANGED)
            continue

        employee_id = coercion.text(row.get("employee_id"), limit=64)
        if not employee_id:
            ctx.issue(Severity.BLOCKER, "missing_employee_id", table, pk, "employee_id")
            ctx.record(table, pk, "staff.StaffProfile", Outcome.SKIPPED,
                       "No employee id.")
            continue
        if StaffProfile.all_objects.filter(employee_id=employee_id).exists():
            ctx.issue(Severity.BLOCKER, "duplicate_employee_id", table, pk, "employee_id",
                      f"{employee_id!r} is already taken.")
            ctx.record(table, pk, "staff.StaffProfile", Outcome.SKIPPED,
                       "Employee id already used.")
            continue

        # `staff.department` and `.designation` are `varchar(100)` holding the
        # *id* of the lookup row — a foreign key stored as text, with no
        # constraint behind it.
        department_pk = ctx.resolve("department", row.get("department"))
        designation_pk = ctx.resolve("staff_designation", row.get("designation"))

        joined = ctx.coerce(
            coercion.legacy_date, row.get("date_of_joining"),
            table=table, pk=pk, field_name="date_of_joining",
            default=timezone.localdate(),
        )

        profile = StaffProfile.objects.create(
            user=_staff_user(ctx, row, employee_id),
            employee_id=employee_id,
            department_id=department_pk,
            designation_id=designation_pk,
            date_of_birth=ctx.coerce(
                coercion.legacy_date, row.get("dob"),
                table=table, pk=pk, field_name="dob", default=None,
            ),
            gender=_STAFF_GENDER.get(coercion.text(row.get("gender")).lower(), ""),
            marital_status=_MARITAL.get(
                coercion.text(row.get("marital_status")).lower(),
                MaritalStatus.UNSPECIFIED,
            ),
            qualification=coercion.text(row.get("qualification"), limit=200),
            work_experience=coercion.text(row.get("work_exp"), limit=200),
            contact_no=coercion.text(row.get("contact_no"), limit=30),
            emergency_contact_no=coercion.text(row.get("emergency_contact_no"), limit=30),
            local_address=coercion.text(row.get("local_address"), limit=300),
            permanent_address=coercion.text(row.get("permanent_address"), limit=300),
            joined_on=joined or timezone.localdate(),
            left_on=ctx.coerce(
                coercion.legacy_date, row.get("date_of_leaving"),
                table=table, pk=pk, field_name="date_of_leaving", default=None,
            ),
            contract_type=_CONTRACT.get(
                coercion.text(row.get("contract_type")).lower(), ""
            ),
            note=coercion.text(row.get("note"), limit=250),
            is_active=ctx.coerce(
                coercion.legacy_bool, row.get("is_active"),
                table=table, pk=pk, field_name="is_active", default=True,
            ),
        )
        ctx.remember(table, pk, profile)
        ctx.record(table, pk, profile, Outcome.CREATED)

        if coercion.text(row.get("password")):
            ctx.issue(
                Severity.DEFECT, "plaintext_password_discarded", table, pk, "password",
                "`staff.password` holds the password in plain text. Not migrated; "
                "the account must go through password reset.",
            )


def _staff_user(ctx: MigrationContext, row, employee_id: str) -> User:
    """
    The sign-in account a staff profile hangs off. `StaffProfile.user` is required.

    The account is created **unusable**: `set_unusable_password()` and
    `must_change_password`. Nobody signs in as a migrated staff member until
    they have been through password reset, which is the only safe way to carry
    accounts across from a system that stored `varchar(50)` plaintext.

    Legacy `users.username` is not used as the username. It is not unique in the
    source, and a collision here would silently attach one person's account to
    another person's employment record.
    """
    table = "staff"
    pk = row["id"]
    first = coercion.text(row.get("name"), limit=100)
    last = coercion.text(row.get("surname"), limit=100)

    username = f"staff.{employee_id}".lower()[:150]
    suffix = 1
    while User.objects.filter(username=username).exists():
        suffix += 1
        username = f"staff.{employee_id}.{suffix}".lower()[:150]

    email = _email(ctx, row.get("email"), table, pk, "email")
    if email and User.objects.filter(email__iexact=email).exists():
        ctx.issue(
            Severity.NOTICE, "duplicate_staff_email", table, pk, "email",
            f"{email!r} is already on another account; left off this one. "
            f"`User.email` is unique here — legacy's was not.",
        )
        email = ""

    user = User(
        username=username,
        email=email or None,
        first_name=first or employee_id,
        last_name=last,
        phone=coercion.text(row.get("contact_no"), limit=30),
        user_type=UserType.STAFF,
        is_active=False,
        must_change_password=True,
    )
    user.set_unusable_password()
    user.save()
    ctx.remember("staff.user", pk, user)
    ctx.record("staff.user", pk, user, Outcome.CREATED,
               "Created inactive with an unusable password.")
    return user
