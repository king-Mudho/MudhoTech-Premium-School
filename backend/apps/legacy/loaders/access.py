"""
Roles, and which staff hold them.

What is **not** migrated, and why
---------------------------------
`users.password varchar(50)`, in plain text. 1,613 of them in one backup in this
repository. Not one is carried across — every migrated account is created
inactive with an unusable password and must go through password reset. Moving
those strings into a new system would move a breach rather than end one.

`permission_category` and `roles_permissions` are not migrated either, and that
is a deliberate refusal rather than an omission. The legacy permission catalogue
is the wrong shape *and* known to be wrong in substance:

* 47 controllers borrow Academics' `class` code instead of holding their own.
* Modules 21 and 22's codes are missing from `permission_category` entirely, so
  twelve checks deny everyone but Super Admin.
* The live catalogue holds 275 rows and the Oxford backup 130 — the same product
  with a different permission set, so there is no canonical mapping to copy.

Copying that onto the rebuilt module/action model would import its gaps under a
new name. Roles are migrated by **name**, with no permissions attached, and the
school grants them deliberately. The list of legacy codes each role held is
recorded as an issue so nobody has to reconstruct it from the dump.
"""

from __future__ import annotations

from apps.accounts.models import Role
from apps.staff.models import StaffProfile

from .. import coercion
from ..context import MigrationContext
from ..models import Outcome, Severity
from ..registry import register


def _slug(name: str) -> str:
    cleaned = "".join(c if c.isalnum() else "-" for c in name.lower())
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-")[:64] or "role"


@register(
    "access",
    depends_on=("people",),
    legacy_tables=("roles", "staff_roles", "users", "roles_permissions"),
    description="Roles by name, and who holds them. No passwords, no permissions.",
)
def load_access(ctx: MigrationContext) -> None:
    _roles(ctx)
    _role_holders(ctx)
    _report_discarded_credentials(ctx)


def _roles(ctx: MigrationContext) -> None:
    table = "roles"
    for row in ctx.rows(table):
        pk = row["id"]
        name = coercion.text(row.get("name"), limit=100)
        if not name:
            ctx.record(table, pk, "accounts.Role", Outcome.SKIPPED, "No name.")
            continue

        code = _slug(coercion.text(row.get("slug")) or name)
        existing = Role.objects.filter(code=code).first()
        if existing is None:
            existing = Role.objects.create(
                code=code,
                name=name,
                description=(
                    "Migrated from legacy. No permissions are attached — the "
                    "legacy catalogue was not copied. See MIGRATION.md."
                ),
                is_system=False,
                is_superuser_role=coercion.legacy_bool(
                    row.get("is_superadmin"), default=False
                ),
                is_active=coercion.legacy_bool(row.get("is_active"), default=True),
            )
            outcome = Outcome.CREATED
            message = "Role name only; no permissions migrated."
        else:
            outcome = Outcome.UNCHANGED
            message = f"Matched the existing {existing.code!r} role by code."
            if existing.permissions.exists():
                # Matching a legacy role onto a role the new system already
                # seeded is the right outcome — but it grants the new system's
                # permissions to whoever held the legacy one, which is a real
                # act and must not happen quietly.
                ctx.issue(
                    Severity.NOTICE, "role_matched_existing", table, pk, "slug",
                    f"legacy role {name!r} matched the existing {existing.code!r} "
                    f"role, which already carries "
                    f"{existing.permissions.count()} permission rows. Everyone "
                    f"who held it in legacy now holds those. Confirm this is "
                    f"intended before cutover.",
                )

        ctx.remember(table, pk, existing)
        ctx.record(table, pk, existing, outcome, message)

    _report_permission_refusal(ctx)


def _report_permission_refusal(ctx: MigrationContext) -> None:
    """Record what each legacy role held, without granting any of it."""
    grants: dict[str, int] = {}
    for row in ctx.rows("roles_permissions"):
        role_pk = str(row.get("role_id"))
        grants[role_pk] = grants.get(role_pk, 0) + 1

    if not grants:
        return

    for role_pk, count in sorted(grants.items(), key=lambda kv: -kv[1]):
        ctx.issue(
            Severity.NOTICE, "permissions_not_migrated", "roles_permissions", role_pk,
            detail=(
                f"legacy role {role_pk} held {count} permission grants. None are "
                f"migrated: the legacy catalogue borrows codes across 47 "
                f"controllers and omits others entirely, so copying it would "
                f"import its gaps. Grant permissions deliberately in the new "
                f"system."
            ),
        )


def _role_holders(ctx: MigrationContext) -> None:
    """`staff_roles` — which staff member holds which role."""
    table = "staff_roles"
    for row in ctx.rows(table):
        pk = row["id"]
        role_pk = ctx.resolve("roles", row.get("role_id"))
        staff_user_pk = ctx.resolve("staff.user", row.get("staff_id"))

        if role_pk is None or staff_user_pk is None:
            ctx.issue(
                Severity.NOTICE, "dangling_reference", table, pk,
                detail=(
                    f"role_id={row.get('role_id')} staff_id={row.get('staff_id')} "
                    f"— one does not resolve."
                ),
            )
            ctx.record(table, pk, "accounts.User.roles", Outcome.SKIPPED,
                       "Role or staff missing.")
            continue

        profile = StaffProfile.all_objects.filter(user_id=staff_user_pk).first()
        if profile is None:
            ctx.record(table, pk, "accounts.User.roles", Outcome.SKIPPED,
                       "Staff profile missing.")
            continue

        profile.user.roles.add(role_pk)
        ctx.record(table, pk, "accounts.User.roles", Outcome.CREATED,
                   f"role {role_pk} granted to user {staff_user_pk}")


def _report_discarded_credentials(ctx: MigrationContext) -> None:
    """
    Count the plaintext passwords left behind, and say so loudly.

    This is the one issue that should be read even if nothing else is.
    """
    plaintext = 0
    accounts = 0
    for row in ctx.rows("users"):
        accounts += 1
        if coercion.text(row.get("password")):
            plaintext += 1

    if not accounts:
        return

    ctx.issue(
        Severity.DEFECT, "plaintext_passwords_discarded", "users",
        detail=(
            f"{plaintext} of {accounts} legacy accounts store their password in "
            f"plain text in `users.password varchar(50)`. None are migrated. "
            f"Every migrated account is inactive with an unusable password and "
            f"must go through password reset. The source dump itself is a "
            f"credential disclosure and should be destroyed after cutover."
        ),
    )
