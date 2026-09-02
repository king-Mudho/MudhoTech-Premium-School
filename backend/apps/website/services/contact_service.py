"""
The public contact form.

★ BR-WEB-003 — the defect this exists to fix. `Welcome::page()` took an
anonymous POST and called, directly:

    $visitor_id   = $this->Visitors_model->add($cont_data);
    $complaint_id = $this->complaint_Model->add($complaint_data);

inserting rows into the school's **internal** `visitors_book` and `complaint`
registers — module 23's tables — with `'source' => 'Online'`. No rate limit, no
verification, no moderation. Anonymous internet traffic wrote straight into
staff-facing data, and a script could fill both registers in a minute.

Here a submission lands in its own queue and stays there. Nothing reaches the
Front Office until a member of staff accepts it, and accepting is a permissioned
act by a named person.
"""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.website.models import (
    ContactKind,
    ContactMessage,
    ContactStatus,
)
from apps.website.services.content_service import WebsiteError, settings


def client_ip(request):
    """
    Only trust `X-Forwarded-For` when the deployment says it sits behind a proxy
    that sets it — otherwise a submitter chooses what the rate limit counts.
    """
    from django.conf import settings as django_settings

    if getattr(django_settings, "USE_X_FORWARDED_FOR", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def recent_from(ip, *, within=timedelta(hours=1)):
    if not ip:
        return ContactMessage.objects.none()
    return ContactMessage.objects.filter(
        ip_address=ip, created_at__gte=timezone.now() - within
    )


@transaction.atomic
def submit(
    *, name, message, kind=ContactKind.ENQUIRY, email="", phone="", subject="",
    request=None,
):
    """
    ★ BR-WEB-003. Accept a submission into the queue, rate-limited by address.

    Legacy had no limit of any kind on a form that wrote to staff tables.
    """
    name = (name or "").strip()
    message = (message or "").strip()
    if not name:
        raise WebsiteError("name_required", "Please give your name.")
    if not message:
        raise WebsiteError("message_required", "Please write a message.")
    if not (email or "").strip() and not (phone or "").strip():
        # Without one of these, nobody can reply — and an unanswerable message
        # is indistinguishable from noise.
        raise WebsiteError(
            "contact_required", "Please give an email address or a phone number."
        )
    if kind not in ContactKind.values:
        raise WebsiteError("unknown_kind", f"'{kind}' is not something we accept.")

    ip = client_ip(request) if request else None
    limit = settings().contact_rate_limit_per_hour
    if ip and recent_from(ip).count() >= limit:
        raise WebsiteError(
            "rate_limited",
            "That is a lot of messages in a short time. Please try again later.",
        )

    return ContactMessage.objects.create(
        kind=kind,
        name=name[:150],
        email=(email or "").strip(),
        phone=(phone or "").strip(),
        subject=(subject or "").strip()[:200],
        message=message,
        ip_address=ip,
    )


@transaction.atomic
def accept(*, contact, user=None, class_level=None):
    """
    ★ A member of staff turning a submission into a Front Office record.

    This is the only path from the public site into module 23's registers, and
    it is a named person's decision.
    """
    if contact.status != ContactStatus.NEW:
        raise WebsiteError(
            "already_handled",
            f"That message was already marked {contact.get_status_display().lower()}.",
        )

    from apps.helpdesk.models import EnquirySource
    from apps.helpdesk.services import frontoffice_service

    if contact.kind == ContactKind.COMPLAINT:
        from apps.helpdesk.models import ComplaintType

        complaint_type = ComplaintType.objects.filter(is_active=True).first()
        if complaint_type is None:
            raise WebsiteError(
                "no_complaint_type",
                "Add a complaint type before accepting complaints from the site.",
            )
        record = frontoffice_service.log_complaint(
            complaint_type=complaint_type,
            name=contact.name,
            contact=contact.phone,
            email=contact.email,
            description=contact.message,
            # Legacy set `'source' => 'Online'` as a free string; here it is the
            # defined choice module 23 built.
            source=EnquirySource.WEBSITE,
            user=user,
        )
        contact.complaint = record
    else:
        record = frontoffice_service.log_enquiry(
            name=contact.name,
            contact=contact.phone,
            email=contact.email,
            description=contact.message,
            source=EnquirySource.WEBSITE,
            class_level=class_level,
            user=user,
        )
        contact.enquiry = record

    contact.status = ContactStatus.ACCEPTED
    contact.handled_by = user
    contact.handled_at = timezone.now()
    contact.save(
        update_fields=[
            "status", "handled_by", "handled_at", "enquiry", "complaint",
            "updated_at",
        ]
    )
    return contact


@transaction.atomic
def mark_spam(*, contact, user=None):
    """Dismiss a submission without it ever touching the Front Office."""
    if contact.status == ContactStatus.ACCEPTED:
        raise WebsiteError(
            "already_accepted",
            "That message has already been turned into a Front Office record.",
        )
    contact.status = ContactStatus.SPAM
    contact.handled_by = user
    contact.handled_at = timezone.now()
    contact.save(
        update_fields=["status", "handled_by", "handled_at", "updated_at"]
    )
    return contact


def queue(*, status=None):
    queryset = ContactMessage.objects.select_related("handled_by")
    if status:
        queryset = queryset.filter(status=status)
    return queryset
