"""
Functional parity — System Settings (remainder) / Administration.

★ **The login log records only successes.** `userlog` holds `user varchar(100)`
(an email), `role varchar(100)` (a display name), an IP, a user agent and a
`login_datetime`. Nothing records a **failed** attempt — the one thing a login
log exists to show. And `admin/Userlog.php`, the screen that displays every
user's email, IP address and user agent, carries **no permission check across
its two methods**, while the `user_log` code exists in `permission_category` and
is checked by nothing.

The record was built to decay: `id int(11)` has no auto-increment and the sample
row carries **`id = 0`**; the identities are name strings, so renaming a role
rewrites history; and `login_datetime timestamp NOT NULL DEFAULT
current_timestamp() ON UPDATE current_timestamp()` **rewrites itself** whenever
the row is touched.

★ **There is no user administration at all.** Accounts appear as a side effect
of admitting a learner or hiring staff, and `Staff_model::checkLogin()` does

    $record->roles = array($roles[0]->name => ...);

so a user holding two roles silently exercises one. Blueprint §4.2 records the
result: Teacher, Accountant and Librarian carry **zero permission rows** between
them, and **269 grant rows** point at role ids absent from `roles`.

★ **The settings tables are not what their names say.** `payment_methods` holds
`RTGS`, `ZWL` and `USD` — it is a **currency list**. `sessions` holds academic
years. `location` carries location, department, designation and description in
one table of `varchar`s. `payment_settings` stores `api_secret_key`, `salt`,
`api_password` and `api_signature` **in plain text**.

And two schema-wide patterns, now measured: **38 of 159 tables** carry
`is_active varchar(255) DEFAULT 'no'` — the dead column found locally in modules
24 and 25 — and **48 tables** store `updated_at` as a **varchar**.
"""

import pytest
from django.db import models
from django.utils import timezone

from apps.accounts.models import (
    AuditEvent,
    LoginEvent,
    LoginOutcome,
    Role,
    User,
)
from apps.accounts.services import audit_service, user_admin_service
from apps.accounts.services.user_admin_service import UserAdminError

pytestmark = pytest.mark.django_db

BASE = "/api/v1/auth"


@pytest.fixture
def admin_user(db, seeded):
    user = User.objects.create_user(username="adm-par", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    return user


# ------------------------------------------------------- ★ the login log


def test_parity_a_failed_attempt_is_recorded(client, db, seeded):
    """
    ★ **Deprecate** MKS — the defect this half of the module exists to fix.

    `userlog` recorded only successful logins, so a run of failed attempts
    against an account left no trace anywhere.
    """
    User.objects.create_user(username="par-signer", password="a-Long-Passphrase-9")

    client.post(
        f"{BASE}/login/",
        {"username": "par-signer", "password": "wrong"},
        content_type="application/json",
    )

    assert LoginEvent.objects.filter(
        outcome=LoginOutcome.BAD_CREDENTIALS
    ).count() == 1


def test_parity_the_login_log_is_permissioned(db, seeded):
    """
    ★ **Deprecate** MKS. `admin/Userlog.php` has **0 checks across 2 methods**
    and shows every user's email, IP and user agent. `user_log` exists in the
    database and is checked by nothing.
    """
    from apps.accounts.views import AuditEventViewSet, LoginEventViewSet

    for view in (LoginEventViewSet, AuditEventViewSet):
        assert view.permission_module == "administration.audit_log"
        assert view.permission_classes


def test_parity_an_identity_is_a_key_not_a_name_string(db, seeded, rf):
    """
    ★ **Deprecate** MKS. `userlog.user varchar(100)` held an email and
    `userlog.role varchar(100)` a display name, so renaming a role rewrote what
    the history appeared to say.
    """
    user = User.objects.create_user(username="par-key", password="x")
    role = Role.objects.get(code="teacher")
    user.roles.add(role)

    audit_service.record_login(
        request=rf.post("/"), username="par-key",
        outcome=LoginOutcome.SUCCESS, user=user,
    )

    field = LoginEvent._meta.get_field("user")
    assert isinstance(field, models.ForeignKey)

    role.name = "Educator"
    role.save()

    event = LoginEvent.objects.get()
    assert event.user == user, "the event still points at the person"


def test_parity_the_timestamp_cannot_rewrite_itself(db, seeded, rf):
    """
    ★ **Deprecate** MKS. `login_datetime timestamp ... ON UPDATE
    current_timestamp()` changed every time the row was touched, so the record
    of when somebody logged in was not a record of anything.
    """
    field = LoginEvent._meta.get_field("occurred_at")

    assert field.auto_now_add is True
    assert field.auto_now is False

    event = audit_service.record_login(
        request=rf.post("/"), username="par-time", outcome=LoginOutcome.SUCCESS
    )
    original = event.occurred_at
    event.user_agent = "changed"
    event.save()
    event.refresh_from_db()

    assert event.occurred_at == original


def test_parity_the_log_has_a_real_primary_key(db, seeded, rf):
    """
    ★ **Deprecate** MKS. `userlog.id int(11) NOT NULL` has no auto-increment,
    and the sample row in the production dump carries **`id = 0`**.
    """
    first = audit_service.record_login(
        request=rf.post("/"), username="a", outcome=LoginOutcome.SUCCESS
    )
    second = audit_service.record_login(
        request=rf.post("/"), username="b", outcome=LoginOutcome.SUCCESS
    )

    assert first.pk and second.pk
    assert first.pk != second.pk


def test_parity_repeated_failures_are_reportable(db, seeded, rf):
    """
    ★ **Improve** MKS. The question a login log exists to answer, which legacy's
    could not be asked because it recorded only the attempts that worked.
    """
    for _ in range(4):
        audit_service.record_login(
            request=rf.post("/"), username="par-target",
            outcome=LoginOutcome.BAD_CREDENTIALS,
        )

    result = audit_service.failed_attempts(threshold=3)

    assert result["rows"][0]["username"] == "par-target"
    assert result["rows"][0]["failures"] == 4


# --------------------------------------------------- ★ user administration


def test_parity_a_user_holds_every_role_they_were_given(admin_user, db, seeded):
    """
    ★ **Deprecate** MKS. `Staff_model::checkLogin()` did

        $record->roles = array($roles[0]->name => ...);

    so only the first role was ever loaded and the rest did nothing.
    """
    user = User.objects.create_user(username="par-multi", password="x")
    teacher = Role.objects.get(code="teacher")
    cashier = Role.objects.get(code="cashier")

    user_admin_service.set_roles(
        user=user, roles=[teacher, cashier], actor=admin_user
    )

    permissions = user.get_permission_map()
    assert "attendance.learner" in permissions, "from Teacher"
    assert "billing.payment" in permissions, "from Cashier"


def test_parity_a_user_is_deactivated_not_deleted(admin_user, db, seeded):
    """
    **Improve** MKS. A user's name is on payments, journal entries and marks.
    Destroying the row would leave those records pointing at nothing.
    """
    user = User.objects.create_user(username="par-leaver", password="x")

    user_admin_service.deactivate(user=user, actor=admin_user)

    assert User.objects.filter(pk=user.pk).exists()
    assert User.objects.get(pk=user.pk).is_active is False


def test_parity_nobody_can_lock_themselves_out(admin_user, db, seeded):
    """
    **Improve** MKS. Legacy had no user administration to get this wrong in —
    but a system that lets the last administrator remove their own access has
    no way back.
    """
    with pytest.raises(UserAdminError) as exc:
        user_admin_service.set_roles(
            user=admin_user,
            roles=[Role.objects.get(code="teacher")],
            actor=admin_user,
        )
    assert exc.value.code == "would_lock_yourself_out"


def test_parity_a_grant_change_is_recorded(admin_user, db, seeded):
    """
    ★ **Improve** MKS. Nothing in legacy recorded who was given what. `userlog`
    logged logins and nothing else, so a role gaining the finance permissions
    left no trace anywhere.
    """
    user = User.objects.create_user(username="par-granted", password="x")

    user_admin_service.set_roles(
        user=user, roles=[Role.objects.get(code="accountant")], actor=admin_user
    )

    event = AuditEvent.objects.get()
    assert event.actor == admin_user
    assert event.target == user
    assert "Accountant" in event.summary


def test_parity_an_account_with_no_roles_is_visible(admin_user, db, seeded):
    """
    ★ **Improve** MKS. In the live MKS database, Teacher, Accountant and
    Librarian carried **zero permission rows** and could not work at all —
    and nothing in the system said so.
    """
    User.objects.create_user(username="par-roleless", password="x")

    assert user_admin_service.account_summary()["without_roles"] >= 1


# ------------------------------------------- ★ the settings that were not settings


def test_parity_payment_methods_are_not_a_currency_list():
    """
    ★ **Deprecate** MKS. The `payment_methods` table holds:

        (3, 'RTGS', 'ZWL-RTGS', 1)
        (4, 'ZWL',  'ZWL',      1)
        (5, 'USD',  'USD',      1)

    Those are **currencies**, not payment methods. Module 8 built a real
    `Currency` model with dated exchange rates; the payment method stays a
    settlement type.
    """
    from apps.billing.models import PaymentMethod
    from apps.schoolsettings.models import Currency

    assert set(PaymentMethod.values) == {
        "cash", "bank_transfer", "mobile_money", "cheque", "card"
    }
    for value in PaymentMethod.values:
        assert not Currency.objects.filter(code__iexact=value).exists()


def test_parity_credentials_are_not_stored_in_the_database():
    """
    ★ **Deprecate** MKS. `payment_settings` carries `api_secret_key`, `salt`,
    `api_password`, `api_signature` and `api_publishable_key` as plain
    `varchar(200)` — the same defect module 25 found in `emailconfig` and
    `smsconfig`.

    No model in this system holds a credential.
    """
    from django.apps import apps as django_apps

    forbidden = ("api_secret", "secret_key", "api_password", "salt", "signature")
    for model in django_apps.get_models():
        if not model._meta.app_label.startswith(("accounts", "schoolsettings", "billing")):
            continue
        for field in model._meta.get_fields():
            name = getattr(field, "name", "")
            assert not any(word in name for word in forbidden), (
                f"{model.__name__}.{name}"
            )


def test_parity_a_flag_is_a_boolean_not_a_varchar_255(db, seeded):
    """
    ★ **Deprecate** MKS — a schema-wide pattern, now measured. **38 of 159
    tables** carry `is_active varchar(255) DEFAULT 'no'`, including
    `sch_settings`, `sessions`, `languages` and `payment_settings`. Modules 24
    and 25 each found it locally; it is 24% of the schema.
    """
    from apps.schoolsettings.models import AcademicYear, Currency

    for model, field_name in (
        (Currency, "is_active"),
        (AcademicYear, "is_current"),
        (User, "is_active"),
    ):
        field = model._meta.get_field(field_name)
        assert isinstance(field, models.BooleanField), f"{model.__name__}.{field_name}"


def test_parity_a_timestamp_is_a_timestamp(db, seeded):
    """
    ★ **Deprecate** MKS. **48 tables** store `updated_at` as a `varchar`,
    `NOT NULL` with no default — so they hold the empty string.
    """
    from apps.schoolsettings.models import AcademicYear

    field = AcademicYear._meta.get_field("updated_at")
    assert isinstance(field, models.DateTimeField)
    assert field.auto_now is True


def test_parity_a_soft_delete_flag_does_not_default_to_deleted():
    """
    ★ **Deprecate** MKS. `languages.is_deleted varchar(10) NOT NULL DEFAULT
    'yes'` — every new language is born deleted. The same shape as module 15's
    `is_returned`, which was inverted at both ends.
    """
    from apps.core.models import SoftDeleteModel

    field = SoftDeleteModel._meta.get_field("deleted_at")
    assert field.null is True
    assert field.default in (None, models.NOT_PROVIDED), (
        "a record is not born deleted"
    )
