"""
Composing a send, and what happens when it goes out.

Legacy sent synchronously inside the request, discarded every return value,
stored an empty recipient list for group sends, and always reported success.
"""

import pytest
from django.core import mail

from apps.messaging.models import (
    Campaign,
    CampaignRecipient,
    CampaignStatus,
    Channel,
    DeliveryStatus,
    RecipientKind,
    SmsProvider,
)
from apps.messaging.services import campaign_service
from apps.messaging.services.campaign_service import CampaignError

pytestmark = pytest.mark.django_db


def _compose(admin_user, segments, **kwargs):
    return campaign_service.compose(
        title=kwargs.pop("title", "School closes Friday"),
        body=kwargs.pop("body", "<p>Term ends at noon.</p>"),
        segments=segments,
        user=admin_user,
        **kwargs,
    )


# ------------------------------------------------------------- ★ composing


def test_a_campaign_starts_as_a_draft(admin_user, all_staff, tendai):
    campaign = _compose(admin_user, [all_staff], send_email=True)

    assert campaign.status == CampaignStatus.DRAFT
    assert campaign.is_editable
    assert campaign.recipients.count() == 0, "nothing is resolved until it is sent"


def test_a_campaign_needs_a_channel(admin_user, all_staff):
    with pytest.raises(CampaignError) as exc:
        _compose(
            admin_user, [all_staff],
            send_email=False, send_sms=False, send_in_app=False,
        )
    assert exc.value.code == "no_channel"


def test_a_campaign_needs_a_title(admin_user, all_staff):
    with pytest.raises(CampaignError) as exc:
        _compose(admin_user, [all_staff], title="   ")
    assert exc.value.code == "title_required"


def test_a_campaign_needs_a_body(admin_user, all_staff):
    with pytest.raises(CampaignError) as exc:
        _compose(admin_user, [all_staff], body="  ")
    assert exc.value.code == "body_required"


# --------------------------------------------------------------- ★ preview


def test_the_preview_counts_before_sending(
    admin_user, all_staff, tendai, bursar, channels_on
):
    """
    ★ Legacy resolved recipients only while sending, so how many messages a
    blast would cost was unknowable until after it had been paid for.
    """
    campaign = _compose(admin_user, [all_staff], send_email=True, send_sms=True)

    result = campaign_service.preview(campaign)

    assert result["people"] == 2
    assert result["by_kind"] == {RecipientKind.STAFF: 2}
    assert result["by_channel"][Channel.EMAIL]["reachable"] == 2
    assert result["by_channel"][Channel.SMS]["reachable"] == 2


def test_the_preview_counts_who_cannot_be_reached(
    admin_user, grade4_learners, rudo, tapiwa, channels_on
):
    """A learner with no mobile is counted as unreachable, not silently dropped."""
    rudo.phone = ""
    rudo.save()

    campaign = _compose(admin_user, [grade4_learners], send_sms=True)
    result = campaign_service.preview(campaign)

    assert result["people"] == 1
    assert result["by_channel"][Channel.SMS] == {"reachable": 0, "no_address": 1}


# ---------------------------------------------------- ★ the recipient record


def test_queueing_writes_a_row_per_recipient(
    admin_user, all_staff, tendai, bursar, channels_on
):
    """
    ★ BR-MSG-002. `send_group()` stored `'group_list' => json_encode(array())` —
    a hardcoded empty array — so a school could message every parent it had and
    keep no record of it.
    """
    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)

    rows = campaign.recipients.all()
    assert rows.count() == 2
    assert {row.name for row in rows} == {"Tendai Moyo", "Ruvimbo Sibanda"}
    assert {row.address for row in rows} == {
        "tendai@school.test", "bursar@school.test"
    }
    assert campaign.status == CampaignStatus.QUEUED


def test_a_guardian_with_two_children_is_written_once(
    admin_user, grade4_guardians, farai, sibling, rudo, channels_on
):
    """★ BR-MSG-003, at the point it matters: one row, so one email."""
    campaign = _compose(
        admin_user, [grade4_guardians], send_email=True, send_in_app=False
    )
    campaign_service.queue(campaign=campaign, user=admin_user)

    assert campaign.recipients.count() == 1


def test_two_people_sharing_an_address_are_written_once(
    admin_user, grade4_learners, rudo, farai, channels_on
):
    """
    ★ A learner whose address of record is their guardian's.

    Legacy appended both and mailed the address twice.
    """
    from apps.messaging.models import AudienceKind, CampaignAudience

    farai.email = rudo.email  # the same inbox
    farai.save()

    campaign = _compose(
        admin_user, [grade4_learners], send_email=True, send_in_app=False
    )
    CampaignAudience.objects.create(
        campaign=campaign,
        kind=AudienceKind.CLASS_GUARDIANS,
        class_section=grade4_learners["class_section"],
    )
    campaign_service.queue(campaign=campaign, user=admin_user)

    rows = campaign.recipients.filter(channel=Channel.EMAIL)
    assert rows.count() == 1
    assert rows.first().address == rudo.email


def test_somebody_with_no_address_is_recorded_as_skipped(
    admin_user, grade4_learners, rudo, channels_on
):
    """Recorded, not silently dropped — legacy's `if ($email != "")` did neither."""
    rudo.email = ""
    rudo.save()

    campaign = _compose(
        admin_user, [grade4_learners],
        send_email=True, send_sms=True, send_in_app=False,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)

    skipped = campaign.recipients.get(channel=Channel.EMAIL)
    assert skipped.status == DeliveryStatus.SKIPPED
    assert "email address" in skipped.error


def test_an_audience_reaching_nobody_is_refused(admin_user, all_staff, channels_on):
    campaign = _compose(admin_user, [all_staff], send_email=True)
    with pytest.raises(CampaignError) as exc:
        campaign_service.queue(campaign=campaign, user=admin_user)
    assert exc.value.code == "no_recipients"


def test_an_audience_with_no_addresses_is_refused(
    admin_user, grade4_learners, rudo, channels_on
):
    rudo.email = ""
    rudo.phone = ""
    rudo.save()

    campaign = _compose(
        admin_user, [grade4_learners],
        send_email=True, send_sms=True, send_in_app=False,
    )
    with pytest.raises(CampaignError) as exc:
        campaign_service.queue(campaign=campaign, user=admin_user)
    assert exc.value.code == "no_reachable_recipients"


# ---------------------------------------------------------------- ★ sending


def test_email_actually_goes_out(admin_user, all_staff, tendai, channels_on):
    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    assert campaign.status == CampaignStatus.SENT
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["tendai@school.test"]
    assert mail.outbox[0].subject == "School closes Friday"

    row = campaign.recipients.get()
    assert row.status == DeliveryStatus.SENT
    assert row.sent_at is not None


def test_the_plain_text_alternative_is_not_html(
    admin_user, all_staff, tendai, channels_on
):
    campaign = _compose(
        admin_user, [all_staff],
        body="<p>Term ends at <b>noon</b>.</p>",
        send_email=True, send_in_app=False,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    assert mail.outbox[0].body == "Term ends at noon."


def test_a_failure_is_recorded_against_the_recipient(
    admin_user, all_staff, tendai, channels_on, monkeypatch
):
    """
    ★ BR-MSG-007. Legacy discarded the return of `send_mail()` and then echoed
    `"Message sent successfully"` regardless.
    """
    from apps.messaging.services import gateways

    monkeypatch.setattr(
        gateways, "send_email",
        lambda **kwargs: gateways.Result(False, "Mailbox full"),
    )

    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    row = campaign.recipients.get()

    assert row.status == DeliveryStatus.FAILED
    assert row.error == "Mailbox full"
    # Every recipient failed, so the campaign failed. It does not say "sent".
    assert campaign.status == CampaignStatus.FAILED


def test_a_partial_failure_still_counts_as_sent(
    admin_user, all_staff, tendai, bursar, channels_on, monkeypatch
):
    from apps.messaging.services import gateways

    real = gateways.send_email

    def one_bad(**kwargs):
        if kwargs["to"] == "bursar@school.test":
            return gateways.Result(False, "Rejected")
        return real(**kwargs)

    monkeypatch.setattr(gateways, "send_email", one_bad)

    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    result = campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    assert result == {"campaign": campaign.pk, "sent": 1, "failed": 1}
    assert campaign.status == CampaignStatus.SENT


def test_email_switched_off_fails_every_recipient(
    admin_user, all_staff, tendai, channels_on
):
    """Switched off is a recorded reason, not a silent no-op."""
    channels_on.email_enabled = False
    channels_on.save()

    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    row = campaign.recipients.get()
    assert row.status == DeliveryStatus.FAILED
    assert row.error == "Email is switched off."
    assert len(mail.outbox) == 0


def test_sms_switched_off_fails_every_recipient(
    admin_user, all_staff, tendai, channels_on
):
    channels_on.sms_enabled = False
    channels_on.save()

    campaign = _compose(admin_user, [all_staff], send_sms=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    row = campaign.recipients.get()
    assert row.status == DeliveryStatus.FAILED
    assert row.error == "SMS is switched off."


def test_sms_goes_through_the_configured_gateway(
    admin_user, all_staff, tendai, channels_on
):
    campaign = _compose(admin_user, [all_staff], send_sms=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    row = campaign.recipients.get()
    assert row.channel == Channel.SMS
    assert row.address == "+263771000001"
    assert row.status == DeliveryStatus.SENT


def test_twilio_without_credentials_reports_why(
    admin_user, all_staff, tendai, channels_on, monkeypatch
):
    """
    ★ BR-MSG-008. Credentials come from the environment. When they are absent
    the campaign says so, rather than reporting success.
    """
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    channels_on.sms_provider = SmsProvider.TWILIO
    channels_on.save()

    campaign = _compose(admin_user, [all_staff], send_sms=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    row = campaign.recipients.get()
    assert row.status == DeliveryStatus.FAILED
    assert "TWILIO_ACCOUNT_SID" in row.error


def test_a_campaign_is_not_delivered_twice(
    admin_user, all_staff, tendai, channels_on
):
    """Re-running the task must not re-send. Legacy had no status to check."""
    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    again = campaign_service.deliver(campaign.pk)

    assert again["error"] == "not_queued"
    assert len(mail.outbox) == 1


def test_queueing_twice_is_refused(admin_user, all_staff, tendai, channels_on):
    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)

    with pytest.raises(CampaignError) as exc:
        campaign_service.queue(campaign=campaign, user=admin_user)
    assert exc.value.code == "already_queued"


def test_a_queued_campaign_cannot_be_edited(
    admin_user, all_staff, tendai, channels_on
):
    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)

    assert not campaign.is_editable
    with pytest.raises(CampaignError) as exc:
        campaign_service.add_segment(
            campaign=campaign, kind="all_learners"
        )
    assert exc.value.code == "campaign_locked"


def test_cancelling_a_draft(admin_user, all_staff, tendai):
    campaign = _compose(admin_user, [all_staff], send_email=True)
    campaign_service.cancel(campaign=campaign, user=admin_user)

    assert campaign.status == CampaignStatus.CANCELLED


def test_a_cancelled_campaign_cannot_be_sent(admin_user, all_staff, tendai):
    campaign = _compose(admin_user, [all_staff], send_email=True)
    campaign_service.cancel(campaign=campaign, user=admin_user)

    with pytest.raises(CampaignError) as exc:
        campaign_service.queue(campaign=campaign, user=admin_user)
    assert exc.value.code == "cancelled"


def test_a_sent_campaign_cannot_be_cancelled(
    admin_user, all_staff, tendai, channels_on
):
    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    with pytest.raises(CampaignError) as exc:
        campaign_service.cancel(campaign=campaign, user=admin_user)
    assert exc.value.code == "already_finished"


# ------------------------------------------------------------- ★ the inbox


def test_in_app_delivery_lands_in_the_inbox(
    admin_user, all_staff, tendai, channels_on
):
    campaign = _compose(admin_user, [all_staff], send_in_app=True)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    inbox = campaign_service.inbox(tendai.user)
    assert inbox.count() == 1
    assert inbox.first().campaign == campaign


def test_somebody_with_no_login_is_skipped_for_in_app(
    admin_user, grade4_learners, rudo, sibling, channels_on
):
    """
    Recorded as skipped with the reason, not quietly omitted.

    Rudo has a login; Tanaka does not. Both are in Grade 4.
    """
    campaign = _compose(admin_user, [grade4_learners], send_in_app=True)
    campaign_service.queue(campaign=campaign, user=admin_user)

    assert campaign.recipients.count() == 2
    skipped = campaign.recipients.get(status=DeliveryStatus.SKIPPED)
    assert skipped.name == "Tanaka Chikafu"
    assert "No login" in skipped.error


def test_a_campaign_reaching_nobody_at_all_is_refused(
    admin_user, grade4_learners, rudo, channels_on
):
    """
    Every recipient unreachable is refused up front, not queued to fail.

    Legacy would have accepted it, sent nothing, and reported success.
    """
    rudo.user = None
    rudo.save()

    campaign = _compose(admin_user, [grade4_learners], send_in_app=True)
    with pytest.raises(CampaignError) as exc:
        campaign_service.queue(campaign=campaign, user=admin_user)
    assert exc.value.code == "no_reachable_recipients"


def test_marking_an_inbox_message_read(admin_user, all_staff, tendai, channels_on):
    campaign = _compose(admin_user, [all_staff], send_in_app=True)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    row = campaign_service.inbox(tendai.user).first()
    campaign_service.mark_read(recipient=row, user=tendai.user)
    campaign_service.mark_read(recipient=row, user=tendai.user)

    row.refresh_from_db()
    assert row.read_at is not None
    assert campaign_service.inbox(tendai.user, unread_only=True).count() == 0


def test_you_cannot_mark_somebody_elses_message_read(
    admin_user, all_staff, tendai, bursar, channels_on
):
    campaign = _compose(admin_user, [all_staff], send_in_app=True)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    theirs = campaign_service.inbox(tendai.user).first()
    with pytest.raises(CampaignError) as exc:
        campaign_service.mark_read(recipient=theirs, user=bursar.user)
    assert exc.value.code == "not_yours"


# ------------------------------------------------------------- ★ the report


def test_the_delivery_report(
    admin_user, all_staff, tendai, bursar, channels_on
):
    """★ What actually happened — the question legacy could not answer."""
    bursar.user.email = None
    bursar.user.save()

    campaign = _compose(
        admin_user, [all_staff], send_email=True, send_in_app=False
    )
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    report = campaign_service.delivery_report(campaign)

    assert report["total"] == 2
    assert report["sent"] == 1
    assert report["skipped"] == 1
    assert report["failed"] == 0
    assert report["by_channel"][Channel.EMAIL]["total"] == 2


def test_the_failure_list(admin_user, all_staff, tendai, bursar, channels_on):
    bursar.user.email = None
    bursar.user.save()

    campaign = _compose(admin_user, [all_staff], send_email=True, send_in_app=False)
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    failures = campaign_service.failures(campaign)
    assert [row.name for row in failures] == ["Ruvimbo Sibanda"]
