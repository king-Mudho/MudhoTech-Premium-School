"""Isolated, local-only settings for a disposable or private preview database.

Set MUDHOTECH_PREVIEW_ROOT and the normal PostgreSQL/Redis variables before
starting. This profile deliberately avoids using the existing upload roots and
keeps external payment and AI integrations disabled.
"""

import os
from copy import deepcopy
from pathlib import Path

from .development import *  # noqa: F403

_preview_root = os.environ.get("MUDHOTECH_PREVIEW_ROOT")
if not _preview_root:
    raise RuntimeError("MUDHOTECH_PREVIEW_ROOT is required for the local preview.")
if not Path(_preview_root).is_absolute():
    raise RuntimeError("MUDHOTECH_PREVIEW_ROOT must be an absolute path.")

_preview_path = Path(_preview_root).resolve()
_workspace_root = BASE_DIR.parent.resolve()  # noqa: F405
_web_root = _workspace_root.parent if _workspace_root.parent.name.lower() == "htdocs" else _workspace_root
if _preview_path == _web_root or _preview_path.is_relative_to(_web_root):
    raise RuntimeError("MUDHOTECH_PREVIEW_ROOT must be outside the web and workspace directory.")
_original_roots = [Path(MEDIA_ROOT).resolve(), Path(PRIVATE_ADMISSION_ROOT).resolve(),  # noqa: F405
                   Path(PRIVATE_HOMEWORK_ROOT).resolve()]  # noqa: F405
_preview_roots = [_preview_path / "media", _preview_path / "private_admission_documents",
                  _preview_path / "private_homework_submissions"]
if any(new == old or new.is_relative_to(old) or old.is_relative_to(new)
       for new in _preview_roots for old in _original_roots):
    raise RuntimeError("Preview storage must not overlap existing school storage.")
# Fail away from the normal school data even when the caller forgets to set
# PostgreSQL or Redis environment variables. Credentials still come from the
# caller; a wrong password fails against this isolated database.
DATABASES = deepcopy(DATABASES)  # noqa: F405
DATABASES["default"].update({"HOST": "127.0.0.1", "PORT": 55433,
                             "NAME": "preview_school", "USER": "preview_school"})
REDIS_URL = "redis://127.0.0.1:56379/0"
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CACHES = deepcopy(CACHES)  # noqa: F405
CACHES["default"]["LOCATION"] = REDIS_URL
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
CORS_ALLOWED_ORIGINS = ["http://localhost:3000"]
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS
MEDIA_ROOT = _preview_path / "media"
PRIVATE_ADMISSION_ROOT = _preview_path / "private_admission_documents"
PRIVATE_HOMEWORK_ROOT = _preview_path / "private_homework_submissions"
PAYNOW_CALLBACK_ENABLED = False
PAYNOW_CHECKOUT_ENABLED = False
PAYNOW_SETTLEMENT_ENABLED = False
PAYNOW_INTEGRATION_ID = ""
PAYNOW_INTEGRATION_KEY = ""
KNOWLEDGE_AI_ENABLED = False
KNOWLEDGE_AI_API_KEY = ""
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
