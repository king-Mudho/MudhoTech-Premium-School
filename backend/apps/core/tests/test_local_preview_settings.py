"""Local preview must not reuse school files or enable external services."""

import importlib

import pytest


def test_preview_uses_isolated_roots_and_disables_external_integrations(monkeypatch, tmp_path):
    monkeypatch.setenv("MUDHOTECH_PREVIEW_ROOT", str(tmp_path))
    monkeypatch.setenv("PAYNOW_CHECKOUT_ENABLED", "True")
    monkeypatch.setenv("PAYNOW_CALLBACK_ENABLED", "True")
    monkeypatch.setenv("PAYNOW_SETTLEMENT_ENABLED", "True")
    monkeypatch.setenv("KNOWLEDGE_AI_ENABLED", "True")
    preview = importlib.import_module("config.settings.local_preview")
    preview = importlib.reload(preview)
    assert preview.MEDIA_ROOT == tmp_path / "media"
    assert preview.PRIVATE_ADMISSION_ROOT == tmp_path / "private_admission_documents"
    assert preview.PRIVATE_HOMEWORK_ROOT == tmp_path / "private_homework_submissions"
    assert preview.DATABASES["default"]["HOST"] == "127.0.0.1"
    assert preview.DATABASES["default"]["PORT"] == 55433
    assert preview.DATABASES["default"]["NAME"] == "preview_school"
    assert preview.DATABASES["default"]["USER"] == "preview_school"
    assert preview.REDIS_URL == "redis://127.0.0.1:56379/0"
    assert preview.CACHES["default"]["LOCATION"] == preview.REDIS_URL
    assert not preview.PAYNOW_CHECKOUT_ENABLED
    assert not preview.PAYNOW_CALLBACK_ENABLED
    assert not preview.PAYNOW_SETTLEMENT_ENABLED
    assert preview.PAYNOW_INTEGRATION_ID == preview.PAYNOW_INTEGRATION_KEY == ""
    assert not preview.KNOWLEDGE_AI_ENABLED
    assert preview.KNOWLEDGE_AI_API_KEY == ""
    assert preview.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"


def test_preview_requires_an_absolute_root(monkeypatch):
    monkeypatch.setenv("MUDHOTECH_PREVIEW_ROOT", "relative-preview")
    with pytest.raises(RuntimeError, match="absolute path"):
        importlib.reload(importlib.import_module("config.settings.local_preview"))


def test_preview_refuses_a_root_inside_the_workspace(monkeypatch):
    from config.settings import development

    monkeypatch.setenv("MUDHOTECH_PREVIEW_ROOT", str(development.BASE_DIR.parent / "preview-files"))
    with pytest.raises(RuntimeError, match="outside the web and workspace"):
        importlib.reload(importlib.import_module("config.settings.local_preview"))


def test_preview_refuses_overlapping_school_storage(monkeypatch):
    from config.settings import development

    monkeypatch.setenv("MUDHOTECH_PREVIEW_ROOT", str(development.PRIVATE_ADMISSION_ROOT))
    with pytest.raises(RuntimeError, match="must not overlap"):
        importlib.reload(importlib.import_module("config.settings.local_preview"))
