"""
Events that raise a message.

Legacy's `notification_setting` held five rows — `student_admission`,
`exam_result`, `fee_submission`, `absent_attendence` (spelled that way in the
data as well as the code) and `login_credential` — and `Mailsmsconf::mailsms()`
switched on them.

Only events with a real trigger are defined here. A rule row for an event that
nothing raises is a switch wired to nothing, and the school cannot tell the
difference between "off" and "never implemented" — which is what four of
legacy's five amounted to once the gateways were unconfigured.

Each notification is a one-recipient campaign, so it lands in the same delivery
record as a bulk send and the same report answers "what did we send this
guardian, and did it arrive?".
"""

from __future__ import annotations

import logging

from apps.messaging.models import (
    CampaignSource,
    NotificationEvent,
    NotificationRule,
    RecipientKind,
)
from apps.messaging.services import campaign_service
from apps.messaging.services.audience_service import Person

logger = logging.getLogger(__name__)


def rule_for(event) -> NotificationRule | None:
    return NotificationRule.objects.filter(event=event, is_active=True).first()


def notify(*, event, title, body, people, user=None):
    """
    Raise one event. Returns the campaign, or None when the rule is off.

    Never raises into the caller: a fee receipt must not fail because the SMS
    gateway is misconfigured. Failures are recorded on the campaign's recipient
    rows, which is where somebody can act on them.
    """
    rule = rule_for(event)
    if rule is None or not rule.channels:
        return None

    people = [person for person in people if person is not None]
    if not people:
        return None

    try:
        campaign = campaign_service.compose(
            title=title,
            body=body,
            send_email=rule.send_email,
            send_sms=rule.send_sms,
            send_in_app=rule.send_in_app,
            source=CampaignSource.AUTOMATIC,
            event=event,
            user=user,
        )
        return campaign_service.queue(
            campaign=campaign, user=user, recipients=people
        )
    except Exception as exc:  # noqa: BLE001 — a notification never breaks its trigger
        logger.warning("Notification for %s could not be raised: %s", event, exc)
        return None


# ------------------------------------------------------- turning rows into people


def guardian_person(guardian) -> Person | None:
    if guardian is None:
        return None
    return Person(
        kind=RecipientKind.GUARDIAN,
        pk=guardian.pk,
        name=guardian.full_name,
        email=guardian.email,
        phone=guardian.phone,
        user_id=guardian.user_id,
    )


def learner_person(learner) -> Person | None:
    if learner is None:
        return None
    return Person(
        kind=RecipientKind.LEARNER,
        pk=learner.pk,
        name=learner.full_name,
        email=learner.email,
        phone=learner.phone,
        user_id=learner.user_id,
    )


def contacts_for(learner) -> list[Person]:
    """
    The learner and their guardians — the people a school tells about a learner.

    The primary guardian comes first: `LearnerGuardian` orders by `-is_primary`.
    """
    if learner is None:
        return []
    people = [learner_person(learner)]
    people += [
        guardian_person(link.guardian)
        for link in learner.guardian_links.select_related("guardian")
    ]
    return [person for person in people if person is not None]


# ------------------------------------------------------------------ the events


def fee_payment_received(*, payment, user=None):
    """
    Raised by `billing.payment_service` when a payment is recorded.

    Legacy's equivalent read `json_decode($sender_details['invoice'])` and
    passed an invoice id to a mail template.
    """
    learner = getattr(payment, "learner", None)
    if learner is None:
        return None

    return notify(
        event=NotificationEvent.FEE_PAYMENT_RECEIVED,
        title=f"Payment received — {learner.full_name}",
        body=(
            f"<p>Thank you. A payment of {payment.amount} was received on "
            f"{payment.received_on} for {learner.full_name}.</p>"
            f"<p>Receipt {payment.number}.</p>"
        ),
        people=contacts_for(learner),
        user=user,
    )


def learner_absent(*, learner, on, user=None):
    """
    Raised by `attendance_service` when a register is taken.

    BR-ATT-006 recorded that newly-absent learners are reported "so guardians
    can be notified" and left the notifying to this module. This is that.
    """
    people = contacts_for(learner)
    if not people:
        return None

    return notify(
        event=NotificationEvent.LEARNER_ABSENT,
        title=f"{learner.full_name} was absent on {on}",
        body=(
            f"<p>{learner.full_name} was marked absent on {on}.</p>"
            "<p>Please contact the school if this is unexpected.</p>"
        ),
        people=people,
        user=user,
    )


def learners_absent(*, learners, on, user=None):
    """
    One notification **per learner**, not one naming them all.

    A single campaign listing every absentee would show each guardian the other
    children's names — legacy's absence mail built exactly such a list
    (`getAbsentStudentlist()`), though it then sent per-student.
    """
    return [
        campaign
        for campaign in (
            learner_absent(learner=learner, on=on, user=user) for learner in learners
        )
        if campaign is not None
    ]
