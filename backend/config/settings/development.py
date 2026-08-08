from .base import *  # noqa: F403

DEBUG = True

# Console email so password-reset flows are inspectable in development.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "no-reply@mudhotech.local"
