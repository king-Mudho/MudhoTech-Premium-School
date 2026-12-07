"""
Composing a send, and carrying it out.

★ BR-MSG-001. The permission is checked on sending, not on opening the compose
screen. `admin/Mailsms.php` had **1 check across 9 methods** and it was on
`compose()`; `send_individual()`, `send_group()` and `send_class()` — the three
that actually email and text the school — had none.

★ BR-MSG-007. Sending happens on a worker, one recipient at a time, and each
outcome is recorded. Legacy looped inside the HTTP request, discarded every
return value, and finished with:

    echo json_encode(array('status' => 0, 'msg' => "Message sent successfully"));

unconditionally — including when `$this->mail_config` was empty and no mail had
been attempted at all.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.messaging.models import (
    Campaign,
    CampaignAudience,
    CampaignRecipient,
    CampaignSource,
    CampaignStatus,
    Channel,
    ChannelSettings,
    DeliveryStatus,
    LOCKED_STATUSES,
)
from apps.messaging.services import audience_service
from apps.messaging.services.audience_service import AudienceError, Person


class CampaignError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def channel_settings() -> ChannelSettings:
    """The single settings row, created on first use."""
    row, _ = ChannelSettings.objects.get_or_create(pk=ChannelSettings.SINGLETON_PK)
    return row


# ------------------------------------------------------------------ composing


@transaction.atomic
def compose(
    *,
    title,
    body,
    segments=(),
    send_email=False,
    send_sms=False,
    send_in_app=True,
    source=CampaignSource.MANUAL,
    event="",
    user=None,
) -> Campaign:
    """Create a draft. Nothing leaves the school until `queue()` is called."""
    if not title.strip():
        raise CampaignError("title_required", "A message needs a title.")
    if not body.strip():
        raise CampaignError("body_required", "A message needs a body.")
    if not (send_email or send_sms or send_in_app):
        raise CampaignError(
            "no_channel", "Choose at least one way to send this."
        )

    campaign = Campaign.objects.create(
        title=title.strip(),
        body=body,
        send_email=send_email,
        send_sms=send_sms,
        send_in_app=send_in_app,
        source=source,
        event=event,
        created_by=user,
        updated_by=user,
    )
    for segment in segments:
        add_segment(campaign=campaign, **segment)
    return campaign


def add_segment(*, campaign, kind, role=None, class_section=None) -> CampaignAudience:
    if not campaign.is_editable:
        raise CampaignError(
            "campaign_locked",
            f"{campaign.title} has already been queued and cannot be changed.",
        )
    audience_service.validate_segment(
        kind=kind, role=role, class_section=class_section
    )
    segment, _ = CampaignAudience.objects.get_or_create(
        campaign=campaign, kind=kind, role=role, class_section=class_section
    )
    return segment


def preview(campaign) -> dict:
    """
    ★ What this send would do, before it does it.

    Legacy resolved recipients only while sending, so the size and cost of a
    blast were unknowable until after it had been paid for.
    """
    people = audience_service.resolve(campaign.audience.all())
    result = audience_service.summarise(people, channels=campaign.channels)
    result["campaign"] = campaign.pk
    return result


# ------------------------------------------------------------------- sending


def _address_rows(campaign, people) -> list[CampaignRecipient]:
    """
    One row per person per channel, deduplicated by address.

    ★ BR-MSG-003. Two people who share an address get one message; a person
    reached by two segments gets one row.
    """
    rows = []
    for channel in campaign.channels:
        seen_addresses = set()
        seen_users = set()
        for person in people:
            address = person.address_for(channel)

            if channel == Channel.IN_APP:
                if person.user_id is None:
                    # No login, so no inbox to deliver to. Recorded, not hidden.
                    rows.append(
                        _row(campaign, channel, person, "", DeliveryStatus.SKIPPED,
                             "No login for an in-app message.")
                    )
                    continue
                if person.user_id in seen_users:
                    continue
                seen_users.add(person.user_id)
                rows.append(_row(campaign, channel, person, "", DeliveryStatus.PENDING))
                continue

            if not address:
                rows.append(
                    _row(campaign, channel, person, "", DeliveryStatus.SKIPPED,
                         f"No {'email address' if channel == Channel.EMAIL else 'mobile number'}.")
                )
                continue
            if address.lower() in seen_addresses:
                continue
            seen_addresses.add(address.lower())
            rows.append(_row(campaign, channel, person, address, DeliveryStatus.PENDING))
    return rows


def _row(campaign, channel, person: Person, address, status, error=""):
    from apps.messaging.models import RecipientKind

    return CampaignRecipient(
        campaign=campaign,
        channel=channel,
        kind=person.kind,
        name=person.name,
        address=address,
        user_id=person.user_id,
        learner_id=person.pk if person.kind == RecipientKind.LEARNER else None,
        guardian_id=person.pk if person.kind == RecipientKind.GUARDIAN else None,
        staff_id=person.pk if person.kind == RecipientKind.STAFF else None,
        status=status,
        error=error,
    )


@transaction.atomic
def queue(*, campaign, user=None, recipients=None) -> Campaign:
    """
    Resolve the audience, write the recipient rows, and hand the run to a worker.

    `recipients` lets a caller name people directly — legacy's `send_individual`,
    and the path an event notification takes. Passing it skips the segments.
    """
    if campaign.status in LOCKED_STATUSES:
        raise CampaignError(
            "already_queued", f"{campaign.title} has already been sent."
        )
    if campaign.status == CampaignStatus.CANCELLED:
        raise CampaignError("cancelled", f"{campaign.title} was cancelled.")

    people = (
        list(recipients)
        if recipients is not None
        else audience_service.resolve(campaign.audience.all())
    )
    if not people:
        raise CampaignError(
            "no_recipients", "That audience reaches nobody."
        )

    rows = _address_rows(campaign, people)
    if not any(row.status == DeliveryStatus.PENDING for row in rows):
        raise CampaignError(
            "no_reachable_recipients",
            "Nobody in that audience has an address for the chosen channels.",
        )

    CampaignRecipient.objects.bulk_create(rows)

    campaign.status = CampaignStatus.QUEUED
    campaign.queued_at = timezone.now()
    campaign.updated_by = user
    campaign.save(
        update_fields=["status", "queued_at", "updated_by", "updated_at"]
    )

    # After commit, so the worker cannot start before the rows are visible.
    from apps.messaging.tasks import run_campaign

    transaction.on_commit(lambda: run_campaign.delay(campaign.pk))
    return campaign


def cancel(*, campaign, user=None) -> Campaign:
    """A draft or a queued run can be stopped. One already sending cannot."""
    if campaign.status in (CampaignStatus.SENT, CampaignStatus.FAILED):
        raise CampaignError("already_finished", f"{campaign.title} has finished.")
    if campaign.status == CampaignStatus.SENDING:
        raise CampaignError(
            "already_sending", f"{campaign.title} is being sent right now."
        )
    if campaign.status == CampaignStatus.CANCELLED:
        raise CampaignError("already_cancelled", f"{campaign.title} was cancelled.")

    campaign.status = CampaignStatus.CANCELLED
    campaign.updated_by = user
    campaign.save(update_fields=["status", "updated_by", "updated_at"])
    return campaign


def deliver(campaign_id) -> dict:
    """
    Carry out one queued campaign. Called by the Celery task.

    Every recipient's outcome is written as it happens, so a run that dies
    halfway leaves a truthful record rather than none.
    """
    from apps.messaging.services import gateways

    # BR-MSG-007. Claim the run in one statement: only the worker whose update
    # moves it from queued to sending goes on. Reading the status and then
    # saving it let two workers both see "queued" and both send.
    now = timezone.now()
    claimed = Campaign.objects.filter(
        pk=campaign_id, status=CampaignStatus.QUEUED
    ).update(status=CampaignStatus.SENDING, started_at=now, updated_at=now)
    try:
        campaign = Campaign.objects.get(pk=campaign_id)
    except Campaign.DoesNotExist:
        return {"error": "not_found"}
    if not claimed:
        # Re-delivery is not a retry mechanism; it would double-send.
        return {"error": "not_queued", "status": campaign.status}

    row = channel_settings()
    pending = campaign.recipients.filter(status=DeliveryStatus.PENDING)

    sent = failed = 0
    connection = None
    if campaign.send_email and pending.filter(channel=Channel.EMAIL).exists():
        connection = gateways.open_email_connection()

    for recipient in pending.iterator():
        result = _deliver_one(
            campaign=campaign,
            recipient=recipient,
            settings_row=row,
            connection=connection,
        )
        if result.ok:
            recipient.status = DeliveryStatus.SENT
            recipient.sent_at = timezone.now()
            sent += 1
        else:
            recipient.status = DeliveryStatus.FAILED
            recipient.error = result.error[:300]
            failed += 1
        recipient.save(update_fields=["status", "error", "sent_at", "updated_at"])

    if connection is not None:
        connection.close()

    campaign.status = (
        CampaignStatus.FAILED if sent == 0 and failed > 0 else CampaignStatus.SENT
    )
    campaign.completed_at = timezone.now()
    campaign.save(update_fields=["status", "completed_at", "updated_at"])

    return {"campaign": campaign.pk, "sent": sent, "failed": failed}


def _deliver_one(*, campaign, recipient, settings_row, connection):
    from apps.messaging.services import gateways

    if recipient.channel == Channel.IN_APP:
        # The row itself is the delivery — it appears on the recipient's board.
        return gateways.Result(True)

    if recipient.channel == Channel.EMAIL:
        if not settings_row.email_enabled:
            return gateways.Result(False, "Email is switched off.")
        return gateways.send_email(
            to=recipient.address,
            subject=campaign.title,
            body=campaign.body,
            from_name=settings_row.email_from_name,
            connection=connection,
        )

    return gateways.send_sms(
        to=recipient.address, body=campaign.body, settings_row=settings_row
    )


# ------------------------------------------------------------------- reading


def inbox(user, *, unread_only=False):
    """In-app messages addressed to this person."""
    queryset = CampaignRecipient.objects.filter(
        user=user, channel=Channel.IN_APP, status=DeliveryStatus.SENT
    ).select_related("campaign")
    if unread_only:
        queryset = queryset.filter(read_at__isnull=True)
    return queryset.order_by("-sent_at", "-id")


def mark_read(*, recipient, user):
    """Marking your own copy read. Idempotent — reading twice is still once."""
    if recipient.user_id != user.pk:
        raise CampaignError(
            "not_yours", "That message was not addressed to you."
        )
    if recipient.read_at is None:
        recipient.read_at = timezone.now()
        recipient.save(update_fields=["read_at", "updated_at"])
    return recipient


# ------------------------------------------------------------------- reports


def delivery_report(campaign) -> dict:
    """
    What actually happened. ★ The question legacy could not answer at all.
    """
    rows = list(campaign.recipients.all())
    by_channel = {}
    for channel in Channel.values:
        subset = [row for row in rows if row.channel == channel]
        if not subset:
            continue
        by_channel[channel] = {
            status: sum(1 for row in subset if row.status == status)
            for status in DeliveryStatus.values
        }
        by_channel[channel]["total"] = len(subset)

    return {
        "campaign": campaign.pk,
        "title": campaign.title,
        "status": campaign.status,
        "queued_at": campaign.queued_at,
        "completed_at": campaign.completed_at,
        "total": len(rows),
        "sent": sum(1 for row in rows if row.status == DeliveryStatus.SENT),
        "failed": sum(1 for row in rows if row.status == DeliveryStatus.FAILED),
        "skipped": sum(1 for row in rows if row.status == DeliveryStatus.SKIPPED),
        "by_channel": by_channel,
    }


def failures(campaign):
    """Every recipient a message did not reach, and why."""
    return campaign.recipients.filter(
        status__in=(DeliveryStatus.FAILED, DeliveryStatus.SKIPPED)
    ).order_by("channel", "name")
