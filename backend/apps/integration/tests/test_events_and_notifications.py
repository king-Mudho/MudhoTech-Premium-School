"""
Something happens in one module, somebody is told by another.

Attendance does not know how to send a message and Messaging does not know what
an absence is. The join is a notification rule and a service call, and it is the
kind of wiring that is easy to write, easy to break, and invisible when broken —
the absence still gets marked, the parent simply never hears.

Three rules hold throughout, and each is asserted rather than assumed:

* **A notification failure never fails the thing that caused it.** A gateway
  being down must not stop a register being marked or a receipt being issued.
* **The worker is dispatched after commit**, so a rolled-back payment cannot
  send a receipt for money that was never taken.
* **A rule that is switched off sends nothing** — quietly, and without the
  caller having to know.
"""

from datetime import date
from decimal import Decimal
from unittest import mock

import pytest

from apps.attendance.models import AttendanceType, LearnerAttendance
from apps.attendance.services import attendance_service
from apps.billing.models import Payment, PaymentMethod
from apps.billing.services import invoicing_service, payment_service
from apps.messaging.models import Campaign, NotificationRule

pytestmark = pytest.mark.django_db


@pytest.fixture
def absent_type(db):
    absent = AttendanceType.objects.filter(counts_as_absence=True).first()
    assert absent is not None, "the foundation seed installs no absent type"
    return absent


@pytest.fixture
def invoiced(school):
    return invoicing_service.raise_invoice(
        enrolment=school["enrolments"][0],
        structure=school["structure"],
        issued_on=date(2026, 1, 12),
    )


def _take_payment(school, amount=Decimal("100")):
    return payment_service.receive_payment(
        learner=school["enrolments"][0].learner,
        amount=amount,
        received_on=date(2026, 1, 20),
        method=PaymentMethod.CASH,
        user=school["cashier"],
    )


def _mark_absent(school, absent_type, user=None, callbacks=None):
    """
    Mark the register, running the on-commit callbacks if the caller passes the
    fixture in.

    Attendance queues its notification on `transaction.on_commit`, so a test
    that does not run the callbacks sees no campaign and would "pass" by
    asserting nothing was sent.
    """
    return attendance_service.mark_learner_register(
        academic_year=school["year"],
        class_section=school["class_section"],
        date=date(2026, 2, 3),
        entries=[
            {
                "enrolment": school["enrolments"][0].pk,
                "attendance_type": absent_type.pk,
            }
        ],
        user=user or school["admin"],
    )


# ------------------------------------------------------------------ the wiring


def test_every_event_a_module_can_raise_has_a_rule(db, seeded):
    """
    A call with no rule behind it is a no-op that looks like it works.

    Billing raises `fee_payment_received` and Attendance raises
    `learner_absent`. If the catalogue and the callers ever drift apart — a
    renamed event, a new one added without a rule — this is where it shows,
    because nothing else would fail.
    """
    from apps.messaging.models import NotificationEvent

    events = set(NotificationRule.objects.values_list("event", flat=True))
    assert set(NotificationEvent.values) <= events
    assert {"fee_payment_received", "learner_absent"} <= events


def test_a_fresh_school_is_silent_until_somebody_switches_a_rule_on(
    school, guardians, invoiced
):
    """
    ★ The default is off, on every channel.

    Legacy seeded five notification types and wired triggers to one of them, so
    a school could switch on a setting that did nothing. Here the switches all
    ship off — which is a deliberate choice, and one worth pinning down: a
    system that starts texting parents the day it is installed is a support
    incident.
    """
    assert not NotificationRule.objects.filter(is_active=True).exists()

    payment = _take_payment(school)

    assert Payment.objects.filter(pk=payment.pk).exists()
    assert not Campaign.objects.exists()


def test_taking_a_payment_tells_the_guardian(notifications_on, school, guardians, invoiced):
    """★ Billing → Messaging."""
    _take_payment(school)

    campaign = Campaign.objects.filter(event="fee_payment_received").first()
    assert campaign is not None, "a receipt was issued and nobody was told"

    # `contacts_for` addresses the learner *and* their guardians, on every
    # channel the rule has switched on — so the guardian's email must be in
    # there, and the count is people x channels rather than one row.
    addresses = set(campaign.recipients.values_list("address", flat=True))
    assert guardians[0].email in addresses, addresses


def test_marking_a_register_absent_tells_the_guardian(
    notifications_on, school, guardians, absent_type,
    django_capture_on_commit_callbacks,
):
    """
    ★ Attendance → Messaging.

    The register is the module a school touches every single morning, so a
    failure here is a daily failure — and one where "nothing happened" is
    indistinguishable from "it worked" without a test.
    """
    with django_capture_on_commit_callbacks(execute=True):
        summary = _mark_absent(school, absent_type)
    assert summary["newly_absent"] == [school["enrolments"][0].pk]

    assert Campaign.objects.filter(event="learner_absent").exists(), (
        "a learner was marked absent and nobody was told"
    )


def test_a_learner_already_marked_absent_is_not_reported_twice(
    notifications_on, school, guardians, absent_type,
    django_capture_on_commit_callbacks,
):
    """
    `newly_absent` means newly. Re-saving a register — which a school does
    whenever it corrects one name — must not send every other parent a second
    message.

    Legacy could not have this bug because it sent nothing, but it had the same
    shape of one: a stale hidden form field made a second attendance row for the
    same learner and day, with nothing in the schema to prevent it.
    """
    with django_capture_on_commit_callbacks(execute=True):
        _mark_absent(school, absent_type)
    first = Campaign.objects.filter(event="learner_absent").count()
    assert first == 1

    with django_capture_on_commit_callbacks(execute=True):
        summary = _mark_absent(school, absent_type)
    assert summary["newly_absent"] == []
    assert Campaign.objects.filter(event="learner_absent").count() == first


# ----------------------------------------------------- a message never breaks a write


def test_a_broken_gateway_does_not_stop_a_payment_being_taken(
    notifications_on, school, guardians, invoiced
):
    """
    ★ The rule that decides whether messaging is a feature or a liability.

    A school's cashier must be able to take money when the SMS provider is down.
    The mock replaces `campaign_service.compose` rather than `notify`, because
    `notify` is the thing doing the swallowing — mocking it would remove the
    behaviour under test.
    """
    with mock.patch(
        "apps.messaging.services.campaign_service.compose",
        side_effect=RuntimeError("gateway down"),
    ):
        payment = _take_payment(school)

    assert Payment.objects.filter(pk=payment.pk).exists(), (
        "the receipt was rolled back because a message could not be sent"
    )
    assert not Campaign.objects.filter(event="fee_payment_received").exists()


def test_a_broken_gateway_does_not_stop_a_register_being_marked(
    notifications_on, school, guardians, absent_type,
    django_capture_on_commit_callbacks,
):
    """The same guarantee, on the path a school uses every morning."""
    with mock.patch(
        "apps.messaging.services.campaign_service.compose",
        side_effect=RuntimeError("gateway down"),
    ):
        with django_capture_on_commit_callbacks(execute=True):
            _mark_absent(school, absent_type)

    assert LearnerAttendance.objects.count() == 1, (
        "the register was rolled back because a message could not be sent"
    )


def test_a_learner_with_no_guardian_is_not_an_error(
    notifications_on, school, invoiced
):
    """
    No guardians at all — the state **70 of the 98 live learners** are in, as
    the migration found.

    A school with incomplete parent contacts must still be able to take money.
    The campaign is still raised and addressed to the learner; what it cannot do
    is reach a parent, and that shows on the recipient rows rather than as an
    exception at the till.
    """
    payment = _take_payment(school)

    assert Payment.objects.filter(pk=payment.pk).exists()
    campaign = Campaign.objects.filter(event="fee_payment_received").first()
    assert campaign is not None
    assert not campaign.recipients.exclude(address="").exists(), (
        "a message was addressed to somebody, but this learner has no contacts"
    )


def test_a_rule_that_is_switched_off_sends_nothing(
    notifications_on, school, guardians, invoiced
):
    """
    A school that does not want fee texts turns the rule off, and Billing does
    not need to know. The receipt is unaffected either way.
    """
    NotificationRule.objects.filter(event="fee_payment_received").update(
        send_email=False, send_sms=False, send_in_app=False
    )

    payment = _take_payment(school)

    assert Payment.objects.filter(pk=payment.pk).exists()
    assert not Campaign.objects.filter(event="fee_payment_received").exists()


# ------------------------------------------------------------- the commit boundary


def test_the_worker_is_dispatched_only_after_the_transaction_commits(
    notifications_on, school, guardians, invoiced, django_capture_on_commit_callbacks
):
    """
    ★ The ordering that stops a receipt going out for money that was never taken.

    `campaign_service.queue` writes the recipient rows and then hands the run to
    Celery **on commit**, so a worker cannot start against rows that are still
    invisible — or that are about to disappear.
    """
    with mock.patch("apps.messaging.tasks.run_campaign.delay") as dispatched:
        with django_capture_on_commit_callbacks(execute=True):
            _take_payment(school)
        assert dispatched.called, "the campaign was queued but never handed to a worker"

    campaign = Campaign.objects.get(event="fee_payment_received")
    dispatched.assert_called_once_with(campaign.pk)


def test_a_rolled_back_payment_dispatches_nothing(
    notifications_on, school, guardians, invoiced, django_capture_on_commit_callbacks
):
    """
    The other half, and the reason the dispatch is on commit rather than inline.

    A notification sent inside the transaction would already have gone out by
    the time the rollback happened.
    """
    from django.db import transaction

    class Rollback(Exception):
        pass

    with mock.patch("apps.messaging.tasks.run_campaign.delay") as dispatched:
        with pytest.raises(Rollback):
            with django_capture_on_commit_callbacks(execute=True):
                with transaction.atomic():
                    _take_payment(school)
                    raise Rollback

        assert not dispatched.called, (
            "a receipt notification was dispatched for a payment that was "
            "rolled back"
        )

    assert not Payment.objects.exists()
    assert not Campaign.objects.filter(event="fee_payment_received").exists()
