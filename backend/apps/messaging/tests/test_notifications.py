"""
Events that raise a message.

Every rule here has a real trigger behind it. Legacy seeded five
`notification_setting` rows and shipped `is_mail` already set to `'1'` on all
five, with the gateways unconfigured — so a school could not tell the
difference between a channel that was off and one that had never worked.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.core import mail

from apps.messaging.models import (
    Campaign,
    CampaignSource,
    Channel,
    NotificationEvent,
    NotificationRule,
)
from apps.messaging.services import notification_service

pytestmark = pytest.mark.django_db


@pytest.fixture
def absence_rule(db, seeded):
    rule = NotificationRule.objects.get(event=NotificationEvent.LEARNER_ABSENT)
    rule.is_active = True
    rule.send_in_app = True
    rule.save()
    return rule


@pytest.fixture
def payment_rule(db, seeded):
    rule = NotificationRule.objects.get(
        event=NotificationEvent.FEE_PAYMENT_RECEIVED
    )
    rule.is_active = True
    rule.send_email = True
    rule.send_in_app = False
    rule.save()
    return rule


# --------------------------------------------------------------- ★ the rules


def test_every_event_has_a_rule(db, seeded):
    """Seeded one-for-one with the events the code actually raises."""
    assert set(
        NotificationRule.objects.values_list("event", flat=True)
    ) == set(NotificationEvent.values)


def test_a_rule_starts_off(db, seeded):
    """
    ★ A school opts in to spending money on SMS.

    Legacy's `notification_setting` shipped with `is_mail` = `'1'` on all five
    rows, so a school that configured SMTP started mailing guardians without
    ever choosing to.
    """
    for rule in NotificationRule.objects.all():
        assert rule.is_active is False
        assert rule.channels == []


def test_an_inactive_rule_raises_nothing(db, seeded, rudo, farai):
    result = notification_service.learner_absent(learner=rudo, on=date(2026, 3, 2))

    assert result is None
    assert Campaign.objects.count() == 0


def test_a_rule_with_no_channels_raises_nothing(db, seeded, rudo, farai):
    rule = NotificationRule.objects.get(event=NotificationEvent.LEARNER_ABSENT)
    rule.is_active = True
    rule.send_email = rule.send_sms = rule.send_in_app = False
    rule.save()

    assert notification_service.learner_absent(learner=rudo, on=date(2026, 3, 2)) is None


# ------------------------------------------------------------ ★ the absence


def test_an_absence_reaches_the_learner_and_the_guardian(
    absence_rule, rudo, farai, channels_on, send_now
):
    with send_now():
        campaign = notification_service.learner_absent(
            learner=rudo, on=date(2026, 3, 2)
        )

    assert campaign is not None
    assert campaign.source == CampaignSource.AUTOMATIC
    assert campaign.event == NotificationEvent.LEARNER_ABSENT
    assert {row.name for row in campaign.recipients.all()} == {
        "Rudo Chikafu", "Farai Chikafu"
    }


def test_each_absent_learner_gets_their_own_notification(
    absence_rule, rudo, sibling, farai, channels_on, send_now
):
    """
    ★ One campaign naming every absentee would show each guardian the other
    children's names.
    """
    with send_now():
        campaigns = notification_service.learners_absent(
            learners=[rudo, sibling], on=date(2026, 3, 2)
        )

    assert len(campaigns) == 2
    assert {c.title for c in campaigns} == {
        "Rudo Chikafu was absent on 2026-03-02",
        "Tanaka Chikafu was absent on 2026-03-02",
    }
    for campaign in campaigns:
        names = {row.name for row in campaign.recipients.all()}
        assert "Chikafu" in " ".join(names)
        # Neither message names the other child.
        other = "Tanaka" if "Rudo" in campaign.title else "Rudo"
        assert other not in campaign.body


def test_a_learner_with_no_guardian_still_notifies_the_learner(
    absence_rule, tapiwa, channels_on, send_now
):
    """Tapiwa has an email but no login, so the message goes by email."""
    absence_rule.send_email = True
    absence_rule.send_in_app = False
    absence_rule.save()

    with send_now():
        campaign = notification_service.learner_absent(
            learner=tapiwa, on=date(2026, 3, 2)
        )

    assert [row.name for row in campaign.recipients.all()] == ["Tapiwa Ncube"]
    assert campaign.recipients.get().address == "tapiwa@school.test"


# ------------------------------------------------------------- ★ the payment


def test_a_payment_notifies_the_guardian(
    payment_rule, rudo, farai, channels_on, send_now
):
    payment = _a_payment(rudo)

    with send_now():
        campaign = notification_service.fee_payment_received(payment=payment)

    assert campaign is not None
    addresses = {row.address for row in campaign.recipients.all()}
    assert "farai@home.test" in addresses
    assert payment.number in campaign.body


def _a_payment(learner):
    from apps.billing.models import Payment

    return Payment.objects.create(
        number="RCT-TEST-1",
        learner=learner,
        amount=Decimal("50.0000"),
        received_on=date(2026, 3, 2),
    )


# ---------------------------------------------------- ★ wired into the modules


def test_taking_a_register_raises_the_absence(
    absence_rule, rudo, farai, year, grade4, channels_on,
    django_capture_on_commit_callbacks,
):
    """
    ★ BR-ATT-006 said absentees are collected "so guardians can be notified".
    This is the wiring that does the notifying.
    """
    from apps.attendance.models import AttendanceType
    from apps.attendance.services import attendance_service

    absent = AttendanceType.objects.get(counts_as_absence=True, is_active=True)
    enrolment = rudo.enrolments.get()

    with django_capture_on_commit_callbacks(execute=True):
        attendance_service.mark_learner_register(
            academic_year=year,
            class_section=grade4,
            date=date.today(),
            entries=[{"enrolment": enrolment.pk, "attendance_type": absent.pk}],
        )

    campaign = Campaign.objects.get(event=NotificationEvent.LEARNER_ABSENT)
    assert "Rudo Chikafu" in campaign.title


def test_a_register_with_nobody_absent_raises_nothing(
    absence_rule, rudo, farai, year, grade4, channels_on,
    django_capture_on_commit_callbacks,
):
    from apps.attendance.models import AttendanceType
    from apps.attendance.services import attendance_service

    present = AttendanceType.objects.filter(
        counts_as_absence=False, is_active=True
    ).first()
    enrolment = rudo.enrolments.get()

    with django_capture_on_commit_callbacks(execute=True):
        attendance_service.mark_learner_register(
            academic_year=year,
            class_section=grade4,
            date=date.today(),
            entries=[{"enrolment": enrolment.pk, "attendance_type": present.pk}],
        )

    assert Campaign.objects.count() == 0


def test_a_notification_never_breaks_its_trigger(
    absence_rule, rudo, farai, channels_on, monkeypatch
):
    """
    ★ A misconfigured gateway must not roll back the thing that happened.

    Legacy had the opposite problem — it could not fail, because it never
    checked anything — but the shape of the risk is the same: a fee receipt
    must not be lost because SMS is broken.
    """
    from apps.messaging.services import campaign_service

    def explode(**kwargs):
        raise RuntimeError("gateway on fire")

    monkeypatch.setattr(campaign_service, "queue", explode)

    assert (
        notification_service.learner_absent(learner=rudo, on=date(2026, 3, 2)) is None
    )


def test_recording_a_payment_survives_a_broken_notification(
    payment_rule, rudo, farai, year, grade4, channels_on, monkeypatch
):
    from apps.billing.models import Payment
    from apps.messaging.services import campaign_service

    def explode(**kwargs):
        raise RuntimeError("gateway on fire")

    monkeypatch.setattr(campaign_service, "queue", explode)

    from apps.billing.services import payment_service

    payment = payment_service.receive_payment(
        learner=rudo, amount=Decimal("50.00"), received_on=date(2026, 3, 2)
    )

    assert Payment.objects.filter(pk=payment.pk).exists()


# ------------------------------------------------------------ the audit trail


def test_an_automatic_campaign_carries_its_event(
    absence_rule, rudo, farai, channels_on, send_now
):
    """One delivery record answers 'what have we sent this guardian?'."""
    with send_now():
        notification_service.learner_absent(learner=rudo, on=date(2026, 3, 2))

    campaign = Campaign.objects.get()
    assert campaign.source == CampaignSource.AUTOMATIC
    assert campaign.event == NotificationEvent.LEARNER_ABSENT
    assert campaign.recipients.exists()
