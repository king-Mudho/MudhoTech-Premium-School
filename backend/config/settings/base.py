"""
Base settings shared by every environment.

Nothing environment-specific and no secrets belong here — everything that varies
is read from the environment (see .env.example).
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:3000"]),
)

environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")
POSTGRES_CLIENT_BIN = env("POSTGRES_CLIENT_BIN", default="")
# The public web address. Printed and QR-encoded on issued documents as
# `<PUBLIC_SITE_URL>/verify/<token>`, so set it before issuing for real.
PUBLIC_SITE_URL = env("PUBLIC_SITE_URL", default="http://localhost:3000")

# Disabled until a merchant account, callback URL and sandbox tests are ready.
PAYNOW_CALLBACK_ENABLED = env.bool("PAYNOW_CALLBACK_ENABLED", default=False)
PAYNOW_INTEGRATION_KEY = env("PAYNOW_INTEGRATION_KEY", default="")
PAYNOW_SETTLEMENT_ENABLED = env.bool("PAYNOW_SETTLEMENT_ENABLED", default=False)
PAYNOW_MERCHANT_CURRENCY = env("PAYNOW_MERCHANT_CURRENCY", default="")
PAYNOW_CHECKOUT_ENABLED = env.bool("PAYNOW_CHECKOUT_ENABLED", default=False)
PAYNOW_INTEGRATION_ID = env("PAYNOW_INTEGRATION_ID", default="")
PAYNOW_RESULT_URL = env("PAYNOW_RESULT_URL", default="")
PAYNOW_RETURN_URL = env("PAYNOW_RETURN_URL", default="")

# ---------------------------------------------------------------- applications

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
]

LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.schoolsettings",
    "apps.academics",
    "apps.learners",
    "apps.staff",
    "apps.attendance",
    "apps.homework",
    "apps.examinations",
    "apps.billing",
    "apps.currency",
    "apps.finance",
    "apps.fixedassets",
    "apps.partners",
    "apps.fleet",
    "apps.payroll",
    "apps.library",
    "apps.inventory",
    "apps.uniforms",
    "apps.dormitory",
    "apps.transport",
    "apps.medical",
    "apps.sport",
    "apps.discipline",
    "apps.certificates",
    "apps.helpdesk",
    "apps.downloads",
    "apps.messaging",
    "apps.reporting",
    "apps.analytics",
    "apps.website",
    # Not a feature module: the legacy data migration and its audit trail.
    "apps.legacy",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# -------------------------------------------------------------------- database

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB"),
        "USER": env("POSTGRES_USER"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST"),
        "PORT": env.int("POSTGRES_PORT"),
        "ATOMIC_REQUESTS": False,  # financial writes wrap themselves explicitly
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ------------------------------------------------------------------------ auth

AUTH_USER_MODEL = "accounts.User"

# Argon2 first. The legacy system stored learner/guardian passwords in plaintext
# (mks/application/models/User_model.php) — nothing is carried over, ever.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------- i18n / time

LANGUAGE_CODE = "en-us"
TIME_ZONE = env("DJANGO_TIME_ZONE", default="Africa/Harare")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
# Admission documents must not be placed under a web server's document root.
PRIVATE_ADMISSION_ROOT = Path(env("PRIVATE_ADMISSION_ROOT", default=str(Path.home() / ".mudhotech" / "private_admission_documents")))
PRIVATE_HOMEWORK_ROOT = Path(env("PRIVATE_HOMEWORK_ROOT", default=str(Path.home() / ".mudhotech" / "private_homework_submissions")))
# No school-specific document policy is assumed. Operators can configure a
# JSON array of rules after the school approves its requirements.
ADMISSION_DOCUMENT_RULES = env("ADMISSION_DOCUMENT_RULES", default="[]")

# ------------------------------------------------------------------------- DRF

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.authentication.SchoolSessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    # Every list endpoint is paginated. The legacy system had zero server-side
    # pagination across 191 client-side DataTables.
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.DefaultPagination",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "password_reset": "5/hour",
        # ★ The one endpoint anonymous traffic may write through.
        # Legacy's equivalent wrote into the staff registers with no limit.
        "contact_form": "10/hour",
        "knowledge_assistant": "30/min",
        "paynow_checkout": "10/min",
        # Public check of a certificate or ID card's verification code.
        "document_verify": "30/min",
    },
}

# The assistant uses curated product guidance only. External AI is opt-in and
# receives the submitted question, never database records or session details.
KNOWLEDGE_AI_ENABLED = env.bool("KNOWLEDGE_AI_ENABLED", default=False)
KNOWLEDGE_AI_API_KEY = env("OPENAI_API_KEY", default="")
KNOWLEDGE_AI_MODEL = env("KNOWLEDGE_AI_MODEL", default="gpt-4.1-mini")

SPECTACULAR_SETTINGS = {
    "TITLE": "MudhoTech Premium School API",
    "DESCRIPTION": "School management platform API. See docs/API_CONVENTIONS.md.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # `Severity` is used for both `Incident.severity` and
    # `IncidentType.default_severity`, which spectacular reports as "multiple
    # names for the same choice set". Naming it once fixes that and the
    # cross-module collision with Medical's alert severity, whose values differ.
    "ENUM_NAME_OVERRIDES": {
        "IncidentSeverityEnum": "apps.discipline.models.Severity.choices",
        # Help Desk reuses one choice set across two models each time —
        # `EnquirySource` on Enquiry and Complaint, `TicketStatus` on both —
        # which spectacular reports as a collision. Naming them once fixes it.
        "HelpDeskSourceEnum": "apps.helpdesk.models.EnquirySource.choices",
        "HelpDeskTicketStatusEnum": "apps.helpdesk.models.TicketStatus.choices",
        # Its two counterparts in the `source` collision.
        "JournalEntrySourceEnum": "apps.finance.models.EntrySource.choices",
        "ExchangeRateSourceEnum": "apps.currency.models.RateSource.choices",
        # Messaging has two `kind` fields, and `AudienceKind` is shared by the
        # announcement and campaign audience tables — three components, one
        # field name, two distinct choice sets.
        "AudienceKindEnum": "apps.messaging.models.AudienceKind.choices",
        "RecipientKindEnum": "apps.messaging.models.RecipientKind.choices",
        # Module 29 adds two more `kind` fields on the public website.
        "WebsitePostKindEnum": "apps.website.models.PostKind.choices",
        "ContactKindEnum": "apps.website.models.ContactKind.choices",
        "PersonGenderEnum": "apps.learners.models.Gender.choices",
        "AdmissionConsentKindEnum": "apps.learners.models.AdmissionConsentKind.choices",
        "PayrollComponentKindEnum": "apps.payroll.models.ComponentKind.choices",
        "HomeworkEvaluationStatusEnum": "apps.homework.models.EvaluationStatus.choices",
    },
}

# ------------------------------------------------------------- celery / redis

REDIS_URL = env("REDIS_URL")

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 30 * 60

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

# ---------------------------------------------------------------------- CORS

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

# -------------------------------------------------------------------- session

SESSION_COOKIE_NAME = "mudhotech_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False  # the SPA must read it to send X-CSRFToken
CSRF_COOKIE_SAMESITE = "Lax"

# ------------------------------------------------------------- account policy

# Legacy MKS had no lockout and no rate limiting of any kind.
ACCOUNT_LOCKOUT_THRESHOLD = env.int("ACCOUNT_LOCKOUT_THRESHOLD", default=5)
ACCOUNT_LOCKOUT_DURATION_MINUTES = env.int("ACCOUNT_LOCKOUT_DURATION_MINUTES", default=15)

# ------------------------------------------------------------------- logging

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{levelname} {asctime} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", default="INFO")},
}
