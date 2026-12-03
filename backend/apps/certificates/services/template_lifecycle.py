"""
Reviewing certificate and ID-card designs before anything is issued from them.

BR-CRT-020  A design is a draft, in review or approved. Only an approved,
            active design issues documents. New designs start as drafts.
BR-CRT-021  A design is approved by someone holding `approve` on its module who
            neither wrote nor submitted the version being approved. Returning
            a design for changes needs the same right and a reason.
BR-CRT-022  Changing anything that prints on an approved or in-review design
            sends it back to draft, so what was approved is exactly what
            issues. Renaming does not.
BR-CRT-023  Retiring stops a design issuing without touching documents already
            issued from it; reinstating lets it issue again under the approval
            it had. A design in review cannot be retired; withdraw it first.

Every step is recorded as a `TemplateEvent`, never edited.
"""

from __future__ import annotations

from django.db import transaction

from apps.certificates.models import (
    CertificateTemplate,
    IdCardTemplate,
    TemplateEvent,
    TemplateStatus,
)
from apps.certificates.services.issuing_service import CertificateError

Action = TemplateEvent.Action

#: Fields that do not print, so changing them leaves the review status alone.
NON_PRINTING = {"name", "is_active", "status", "updated_by", "created_by", "updated_at", "created_at"}


def _link(template) -> dict:
    if isinstance(template, CertificateTemplate):
        return {"certificate_template": template}
    if isinstance(template, IdCardTemplate):
        return {"id_card_template": template}
    raise TypeError(f"Not a design: {template!r}")


def record(template, action: str, *, user=None, note: str = "", fields=None) -> TemplateEvent:
    return TemplateEvent.objects.create(
        **_link(template), action=action, status=template.status, note=(note or "")[:500],
        fields=sorted(fields or []), actor=user if getattr(user, "is_authenticated", False) else None,
    )


def history(template):
    return template.events.select_related("actor").order_by("created_at", "id")


def printing_changes(template, new_values: dict) -> list[str]:
    """The printing fields whose values differ from what is saved."""
    changed = []
    for key, value in new_values.items():
        if key in NON_PRINTING:
            continue
        current = getattr(template, key, None)
        if hasattr(current, "pk"):
            current = current.pk
        if hasattr(value, "pk"):
            value = value.pk
        if hasattr(current, "name") and not isinstance(current, str):  # file fields
            current = current.name or None
            value = getattr(value, "name", value) or None
        if current != value:
            changed.append(key)
    return changed


def after_save(template, *, created: bool, changed: list[str], user=None):
    """BR-CRT-022. Called by the save services once the design is written."""
    if created:
        record(template, Action.CREATED, user=user)
        return
    if not changed:
        return
    if template.status != TemplateStatus.DRAFT:
        template.status = TemplateStatus.DRAFT
        template.save(update_fields=["status"])
    record(template, Action.CHANGED, user=user, fields=changed)


def _locked(template):
    return type(template).objects.select_for_update().get(pk=template.pk)


def _require(template, *allowed: str, verb: str):
    if template.status not in allowed:
        raise CertificateError(
            "wrong_status",
            f"{template.name} is {template.get_status_display().lower()}, so it cannot be {verb}.",
        )


def _check_ready(template):
    """A design must draw cleanly before anyone is asked to approve it."""
    if isinstance(template, CertificateTemplate):
        if template.layout_version_id:
            from apps.certificates.services import layout_service

            layout_service.require_usable(template.layout_version)
        elif not template.design and not template.body.strip():
            raise CertificateError("empty_template", "Add the certificate wording before submitting it.")
    elif template.layout_version_id:
        from apps.certificates.services import layout_service

        layout_service.require_usable(template.layout_version)
    elif not template.design and not template.visible_fields:
        raise CertificateError("empty_template", "Choose at least one field to print before submitting it.")


def _authors_since_approval(template) -> set[int]:
    """Everyone who wrote or submitted the version now in review."""
    events = list(template.events.order_by("-created_at", "-id").values("action", "actor_id"))
    authors = set()
    for event in events:
        if event["action"] in (Action.APPROVED, Action.UPGRADED):
            break
        if event["action"] in (Action.CREATED, Action.CHANGED, Action.SUBMITTED) and event["actor_id"]:
            authors.add(event["actor_id"])
    return authors


@transaction.atomic
def submit(template, *, user=None, note: str = ""):
    template = _locked(template)
    _require(template, TemplateStatus.DRAFT, verb="submitted")
    if not template.is_active:
        raise CertificateError("template_retired", f"{template.name} is retired. Reinstate it first.")
    _check_ready(template)
    template.status = TemplateStatus.IN_REVIEW
    template.save(update_fields=["status"])
    record(template, Action.SUBMITTED, user=user, note=note)
    return template


@transaction.atomic
def withdraw(template, *, user=None, note: str = ""):
    template = _locked(template)
    _require(template, TemplateStatus.IN_REVIEW, verb="withdrawn from review")
    template.status = TemplateStatus.DRAFT
    template.save(update_fields=["status"])
    record(template, Action.WITHDRAWN, user=user, note=note)
    return template


@transaction.atomic
def approve(template, *, user, note: str = ""):
    """BR-CRT-021."""
    template = _locked(template)
    _require(template, TemplateStatus.IN_REVIEW, verb="approved")
    if user is not None and user.pk in _authors_since_approval(template):
        raise CertificateError(
            "own_design",
            "You wrote or submitted this version, so someone else must approve it.",
        )
    _check_ready(template)
    template.status = TemplateStatus.APPROVED
    template.save(update_fields=["status"])
    record(template, Action.APPROVED, user=user, note=note)
    return template


@transaction.atomic
def return_for_changes(template, *, user, note: str):
    template = _locked(template)
    _require(template, TemplateStatus.IN_REVIEW, verb="returned")
    if not (note or "").strip():
        raise CertificateError("note_required", "Say what needs to change.")
    template.status = TemplateStatus.DRAFT
    template.save(update_fields=["status"])
    record(template, Action.RETURNED, user=user, note=note.strip())
    return template


@transaction.atomic
def retire(template, *, user=None, note: str = ""):
    """BR-CRT-023."""
    template = _locked(template)
    if not template.is_active:
        raise CertificateError("already_retired", f"{template.name} is already retired.")
    if template.status == TemplateStatus.IN_REVIEW:
        raise CertificateError("in_review", f"{template.name} is in review. Withdraw it before retiring it.")
    template.is_active = False
    template.save(update_fields=["is_active"])
    record(template, Action.RETIRED, user=user, note=note)
    return template


@transaction.atomic
def reinstate(template, *, user=None, note: str = ""):
    template = _locked(template)
    if template.is_active:
        raise CertificateError("not_retired", f"{template.name} is not retired.")
    template.is_active = True
    template.save(update_fields=["is_active"])
    record(template, Action.REINSTATED, user=user, note=note)
    return template


def require_issuable(template):
    """BR-CRT-020. Raised by issuing before anything is drawn."""
    if not template.is_active:
        raise CertificateError("template_inactive", f"{template.name} is no longer in use.")
    if template.status != TemplateStatus.APPROVED:
        raise CertificateError(
            "template_not_approved",
            f"{template.name} is {template.get_status_display().lower()}; only approved designs can be issued.",
        )
