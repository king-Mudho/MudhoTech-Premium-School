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
        self.failed_login_attempts += 1
        fields = ["failed_login_attempts"]
        if self.failed_login_attempts >= threshold:
            self.locked_until = timezone.now() + timezone.timedelta(minutes=lock_minutes)
            fields.append("locked_until")
        self.save(update_fields=fields)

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
