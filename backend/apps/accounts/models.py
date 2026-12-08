"""
Identity, roles and permissions.

Design notes vs. the legacy system (see docs/MASTER_BLUEPRINT.md §4):

* MKS had two unrelated session identities — `admin` (staff, bcrypt) and
  `student` (learners AND guardians, PLAINTEXT passwords). Here there is one User
  table, one hasher, and a `user_type` discriminator.
* MKS resolved "is this a superuser?" by comparing a role name to the literal
  string 'Super Admin'. Here it is an explicit flag.
* MKS loaded only the FIRST of a user's roles at login, silently dropping the
  rest. Here roles are a real many-to-many and all of them resolve.
* MKS had 47 controllers borrowing the Academics `class` permission because they
  had none of their own. Here every module declares its own codename, and a view
  without a declared module fails closed.
* MKS had no lockout and no rate limiting. Both exist here.
"""

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel

# --------------------------------------------------------------- permissions

#: The action verbs a role can be granted on a module.
#: `approve` is new — MKS faked approval workflows (leave requests, payroll,
#: discipline) using can_edit.
ACTIONS = ("view", "add", "change", "delete", "approve")


class PermissionGroup(TimeStampedModel):
    """A top-level area of the product, e.g. 'billing'. Toggling it off hides the whole area."""

    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    sequence = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("sequence", "name")

    def __str__(self):
        return self.name


class PermissionModule(TimeStampedModel):
    """
    A permissionable unit inside a group, e.g. 'billing.invoice'.

    `supports_approve` keeps the approve flag meaningful only where a real
    approval step exists.
    """

    group = models.ForeignKey(
        PermissionGroup, on_delete=models.CASCADE, related_name="modules"
    )
    code = models.CharField(
        max_length=100,
        unique=True,
        validators=[
            RegexValidator(
                r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$",
                "Module codes look like 'group.module', lowercase.",
            )
        ],
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    sequence = models.PositiveIntegerField(default=0)
    supports_approve = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("group__sequence", "sequence", "name")

    def __str__(self):
        return self.code


class Role(AuditedModel):
    code = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    #: System roles cannot be deleted through the API.
    is_system = models.BooleanField(default=False)
    #: Explicit — never a string comparison against the role name.
    is_superuser_role = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class RolePermission(TimeStampedModel):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="permissions")
    module = models.ForeignKey(
        PermissionModule, on_delete=models.CASCADE, related_name="role_permissions"
    )
    can_view = models.BooleanField(default=False)
    can_add = models.BooleanField(default=False)
    can_change = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)
    can_approve = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("role", "module"), name="uniq_role_module_permission"
            )
        ]
        ordering = ("role__name", "module__code")

    def __str__(self):
        return f"{self.role.code}:{self.module.code}"

    def granted_actions(self):
        return {a for a in ACTIONS if getattr(self, f"can_{a}")}


# --------------------------------------------------------------------- users


class UserType(models.TextChoices):
    STAFF = "staff", "Staff"
    LEARNER = "learner", "Learner"
    GUARDIAN = "guardian", "Guardian"


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, username, email, password, **extra):
        if not username:
            raise ValueError("A username is required.")
        email = self.normalize_email(email) if email else None
        user = self.model(username=username, email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, username, email=None, password=None, **extra):
        extra.setdefault("is_staff_member", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(username, email, password, **extra)

    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault("is_staff_member", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("user_type", UserType.STAFF)
        extra.setdefault("is_active", True)
        if extra.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(username, email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    username = models.CharField(max_length=150, unique=True, db_index=True)
    #: Optional — learners and guardians frequently have no email address.
    email = models.EmailField(unique=True, null=True, blank=True)
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=30, blank=True)

    user_type = models.CharField(
        max_length=20, choices=UserType.choices, default=UserType.STAFF, db_index=True
    )
    roles = models.ManyToManyField(Role, blank=True, related_name="users")

    is_active = models.BooleanField(default=True)
    #: Django admin access. Named to avoid colliding with user_type == staff.
    is_staff_member = models.BooleanField(default=False)

    # Lockout — MKS had none.
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_ip = models.GenericIPAddressField(null=True, blank=True)
    must_change_password = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ("username",)

    def __str__(self):
        return self.username

    # Django admin expects `is_staff`.
    @property
    def is_staff(self):
        return self.is_staff_member

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip() or self.username

    # ------------------------------------------------------------ lockout

    @property
    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def register_failed_login(self, threshold, lock_minutes):
        # BR-AUTH-003. Count in the database, not on this copy: parallel wrong
        # guesses each loaded the same count and saved "+1" over each other,
        # so a burst of attempts never reached the lockout threshold.
        type(self).objects.filter(pk=self.pk).update(
            failed_login_attempts=models.F("failed_login_attempts") + 1
        )
        type(self).objects.filter(
            pk=self.pk, failed_login_attempts__gte=threshold
        ).update(locked_until=timezone.now() + timezone.timedelta(minutes=lock_minutes))
        self.refresh_from_db(fields=["failed_login_attempts", "locked_until"])

    def reset_failed_logins(self, ip=None):
        self.failed_login_attempts = 0
        self.locked_until = None
        self.last_login_ip = ip
        self.save(
            update_fields=["failed_login_attempts", "locked_until", "last_login_ip"]
        )

    # -------------------------------------------------------- permissions

    def get_permission_map(self):
        """
        Resolve every role into {module_code: [actions]}.

        Union across all roles — unlike MKS, which read only the first role.
        Superusers get every active module.
        """
        if self.is_superuser or self.roles.filter(is_superuser_role=True).exists():
            return {
                m.code: list(ACTIONS)
                for m in PermissionModule.objects.filter(
                    is_active=True, group__is_active=True
                )
            }

        resolved = {}
        qs = (
            RolePermission.objects.filter(
                role__in=self.roles.filter(is_active=True),
                module__is_active=True,
                module__group__is_active=True,
            )
            .select_related("module")
        )
        for rp in qs:
            resolved.setdefault(rp.module.code, set()).update(rp.granted_actions())
        return {code: sorted(actions) for code, actions in resolved.items() if actions}

    def has_module_action(self, module_code, action):
        if self.is_superuser:
            return True
        return action in self.get_permission_map().get(module_code, ())


class PasswordResetToken(TimeStampedModel):
    """Single-use, expiring reset token."""

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="password_reset_tokens"
    )
    token_hash = models.CharField(max_length=128, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    @property
    def is_usable(self):
        return self.used_at is None and self.expires_at > timezone.now()


class LoginOutcome(models.TextChoices):
    SUCCESS = "success", "Signed in"
    BAD_CREDENTIALS = "bad_credentials", "Wrong username or password"
    INACTIVE = "inactive", "Account not active"
    LOCKED = "locked", "Account locked"


class LoginEvent(models.Model):
    """
    Every attempt to sign in, successful or not.

    ★ Legacy's `userlog` recorded **only successful logins**, so a run of failed
    attempts against an account left no trace at all — the one thing a login log
    exists to show. It also stored the user as `varchar(100)` (an email) and the
    role as `varchar(100)` (a display name), so renaming a role rewrote history;
    its `id int(11)` had no auto-increment and the sample row carries `id = 0`;
    and `login_datetime timestamp ... ON UPDATE current_timestamp()` **rewrote
    itself** whenever the row was touched.

    And `admin/Userlog.php` — the screen that displays all of it, including every
    user's email, IP address and user agent — has **no permission check across
    its two methods**, while the `user_log` permission code exists in the
    database and is checked by nothing.

    Append-only: no `updated_at`, and the admin forbids adding, changing and
    deleting.
    """

    #: Null for an attempt against a username that does not exist — the attempt
    #: still happened and is still worth seeing.
    user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="login_events",
    )
    #: What was typed. Kept even when it matched nobody.
    username = models.CharField(max_length=150, db_index=True)
    outcome = models.CharField(
        max_length=20, choices=LoginOutcome.choices, db_index=True
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)
    #: `auto_now_add`, never `auto_now` — a login time that can change is not a
    #: record of when somebody logged in.
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-occurred_at", "-id")
        indexes = [models.Index(fields=("outcome", "occurred_at"))]

    def __str__(self):
        return f"{self.username} {self.outcome} at {self.occurred_at}"

    @property
    def succeeded(self):
        return self.outcome == LoginOutcome.SUCCESS


class AuditAction(models.TextChoices):
    """
    The security-significant acts this system records centrally.

    Deliberately not "everything that ever changed": every business record in
    this system already carries `created_by`, `updated_by` and its own history —
    a payment knows who took it, a journal entry knows who posted it. Duplicating
    that into a second log would create two answers to one question.

    What no record carries is who was given the *ability* to do those things.
    That is what this log is for.
    """

    LOGOUT = "logout", "Signed out"
    PASSWORD_CHANGED = "password_changed", "Changed their password"
    PASSWORD_RESET = "password_reset", "Reset a password"
    USER_CREATED = "user_created", "Created a user"
    USER_ACTIVATED = "user_activated", "Activated a user"
    USER_DEACTIVATED = "user_deactivated", "Deactivated a user"
    ROLES_CHANGED = "roles_changed", "Changed a user's roles"
    ROLE_PERMISSIONS_CHANGED = (
        "role_permissions_changed", "Changed a role's permissions"
    )


class AuditEvent(models.Model):
    """
    Who was given what, and by whom.

    ★ Legacy had no equivalent. Its `userlog` logged logins and nothing else, so
    a role gaining the finance permissions left no record anywhere.

    Append-only.
    """

    action = models.CharField(max_length=32, choices=AuditAction.choices, db_index=True)
    #: Who did it. Null when the actor is gone; `actor_label` keeps the name.
    actor = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="audit_events_performed",
    )
    actor_label = models.CharField(max_length=150, blank=True)
    #: Who or what it was done to.
    target = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="audit_events_received",
    )
    target_label = models.CharField(max_length=200, blank=True)
    #: A sentence a person can read, written when the event is recorded.
    summary = models.CharField(max_length=400)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-occurred_at", "-id")
        indexes = [models.Index(fields=("action", "occurred_at"))]

    def __str__(self):
        return f"{self.actor_label} {self.action} at {self.occurred_at}"
