"""
Messages over HTTP.

★ Every endpoint is permissioned, and **sending** carries its own grant.
Legacy's `admin/Mailsms.php` had one check across nine methods, on the method
that renders the compose form, while the three that email and text the school
had none at all.
"""

from datetime import date

import pytest
from django.core import mail

from apps.messaging.models import (
    Campaign,
    CampaignStatus,
    Channel,
    DeliveryStatus,
    SmsProvider,
)
from apps.messaging.services import campaign_service

pytestmark = pytest.mark.django_db

BASE = "/api/v1/messages"


def _rows(response):
    payload = response.json()
    return payload["results"] if isinstance(payload, dict) else payload


# ------------------------------------------------------- ★ the notice board


def test_posting_a_notice(admin_client, grade4, teacher_role):
    response = admin_client.post(
        f"{BASE}/announcements/",
        {
            "title": "Grade 4 outing",
            "body": "<p>Friday.</p>",
            "segments": [
                {"kind": "class_learners", "class_section": grade4.pk},
                {"kind": "staff_role", "role": teacher_role.pk},
            ],
        },
        format="json",
    )

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["is_published"] is True
    assert len(body["audience"]) == 2


def test_a_notice_needs_an_audience(admin_client):
    response = admin_client.post(
        f"{BASE}/announcements/",
        {"title": "To nobody", "body": "<p>x</p>", "segments": []},
        format="json",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "audience_required"


def test_a_class_segment_without_a_class_is_refused(admin_client):
    response = admin_client.post(
        f"{BASE}/announcements/",
        {
            "title": "Which class?",
            "body": "<p>x</p>",
            "segments": [{"kind": "class_learners"}],
        },
        format="json",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "class_section_required"


def test_an_unknown_audience_kind_is_rejected(admin_client):
    response = admin_client.post(
        f"{BASE}/announcements/",
        {
            "title": "Everyone everywhere",
            "body": "<p>x</p>",
            "segments": [{"kind": "the_whole_world"}],
        },
        format="json",
    )

    assert response.status_code == 400


def test_an_unknown_class_section_is_refused(admin_client):
    response = admin_client.post(
        f"{BASE}/announcements/",
        {
            "title": "Ghost class",
            "body": "<p>x</p>",
            "segments": [{"kind": "class_learners", "class_section": 999999}],
        },
        format="json",
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "unknown_class_section"


def test_a_learner_sees_only_notices_posted_to_them(
    admin_client, learner_client, grade4, grade5
):
    for label, section in (("Grade 4 outing", grade4), ("Grade 5 outing", grade5)):
        admin_client.post(
            f"{BASE}/announcements/",
            {
                "title": label,
                "body": "<p>x</p>",
                "segments": [
                    {"kind": "class_learners", "class_section": section.pk}
                ],
            },
            format="json",
        )

    titles = {row["title"] for row in _rows(learner_client.get(f"{BASE}/announcements/"))}
    assert titles == {"Grade 4 outing"}


def test_a_guardian_sees_the_guardian_notice(
    admin_client, guardian_client, learner_client, grade4
):
    admin_client.post(
        f"{BASE}/announcements/",
        {
            "title": "Parents' evening",
            "body": "<p>Thursday.</p>",
            "segments": [{"kind": "class_guardians", "class_section": grade4.pk}],
        },
        format="json",
    )

    assert {row["title"] for row in _rows(guardian_client.get(f"{BASE}/announcements/"))} == {
        "Parents' evening"
    }
    assert _rows(learner_client.get(f"{BASE}/announcements/")) == []


def test_somebody_with_no_grant_is_refused(librarian_client, notice):
    """`HasModulePermission` fails closed."""
    assert librarian_client.get(f"{BASE}/announcements/").status_code == 403


def test_an_anonymous_caller_is_refused(notice):
    from rest_framework.test import APIClient

    response = APIClient().get(f"{BASE}/announcements/")
    assert response.status_code in (401, 403)
    assert "error" in response.data


def test_marking_a_notice_read(teacher_client, notice):
    response = teacher_client.post(f"{BASE}/announcements/{notice.pk}/read/")

    assert response.status_code == 200
    assert response.json()["is_read"] is True

    row = next(
        r for r in _rows(teacher_client.get(f"{BASE}/announcements/"))
        if r["id"] == notice.pk
    )
    assert row["is_read"] is True


def test_marking_a_notice_read_twice(teacher_client, notice):
    """★ Legacy inserted another row every time."""
    from apps.messaging.models import AnnouncementRead

    teacher_client.post(f"{BASE}/announcements/{notice.pk}/read/")
    teacher_client.post(f"{BASE}/announcements/{notice.pk}/read/")

    assert AnnouncementRead.objects.filter(announcement=notice).count() == 1


def test_you_cannot_mark_a_notice_that_is_not_yours(learner_client, notice):
    response = learner_client.post(f"{BASE}/announcements/{notice.pk}/read/")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_for_you"


def test_marking_a_notice_that_does_not_exist(teacher_client):
    response = teacher_client.post(f"{BASE}/announcements/999999/read/")

    assert response.status_code == 404


def test_withdrawing_a_notice(admin_client, notice):
    response = admin_client.post(f"{BASE}/announcements/{notice.pk}/withdraw/")

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert response.json()["is_published"] is False


def test_a_learner_cannot_withdraw_a_notice(learner_client, notice):
    assert (
        learner_client.post(f"{BASE}/announcements/{notice.pk}/withdraw/").status_code
        == 403
    )


def test_a_learner_cannot_post_a_notice(learner_client, grade4):
    response = learner_client.post(
        f"{BASE}/announcements/",
        {
            "title": "No homework today",
            "body": "<p>Trust me.</p>",
            "segments": [{"kind": "class_learners", "class_section": grade4.pk}],
        },
        format="json",
    )
    assert response.status_code == 403


def test_a_teacher_may_post_but_does_not_run_the_board(
    teacher_client, admin_client, grade5, grade4
):
    """
    A teacher holds `change` so they can manage their own notice. That must not
    hand them every other notice on the board.
    """
    admin_client.post(
        f"{BASE}/announcements/",
        {
            "title": "Grade 5 guardians only",
            "body": "<p>x</p>",
            "segments": [{"kind": "class_guardians", "class_section": grade5.pk}],
        },
        format="json",
    )
    mine = teacher_client.post(
        f"{BASE}/announcements/",
        {
            "title": "My own notice",
            "body": "<p>x</p>",
            "segments": [{"kind": "class_learners", "class_section": grade4.pk}],
        },
        format="json",
    )
    assert mine.status_code == 201

    titles = {row["title"] for row in _rows(teacher_client.get(f"{BASE}/announcements/"))}
    assert "My own notice" in titles
    assert "Grade 5 guardians only" not in titles


def test_readership(admin_client, teacher_client, notice, tendai, bursar):
    teacher_client.post(f"{BASE}/announcements/{notice.pk}/read/")

    response = admin_client.get(f"{BASE}/announcements/{notice.pk}/readership/")

    assert response.status_code == 200
    assert response.json()["read"] == 1
    assert response.json()["unread"] == 1


def test_a_learner_cannot_see_readership(learner_client, notice):
    assert (
        learner_client.get(f"{BASE}/announcements/{notice.pk}/readership/").status_code
        == 403
    )


# ----------------------------------------------------------- ★ the campaign


def _draft(admin_client, grade4, **overrides):
    payload = {
        "title": "School closes Friday",
        "body": "<p>Term ends at noon.</p>",
        "segments": [{"kind": "class_guardians", "class_section": grade4.pk}],
        "send_email": True,
        "send_in_app": False,
    }
    payload.update(overrides)
    return admin_client.post(f"{BASE}/campaigns/", payload, format="json")


def test_composing_a_campaign(admin_client, grade4):
    response = _draft(admin_client, grade4)

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["status"] == "draft"
    assert body["channels"] == ["email"]
    assert body["is_editable"] is True


def test_a_campaign_needs_a_channel(admin_client, grade4):
    response = _draft(
        admin_client, grade4, send_email=False, send_sms=False, send_in_app=False
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_channel"


def test_previewing_before_sending(admin_client, grade4, farai, sibling, rudo):
    """★ The count legacy could not produce until after the money was spent."""
    campaign_id = _draft(admin_client, grade4).json()["id"]

    response = admin_client.get(f"{BASE}/campaigns/{campaign_id}/preview/")

    assert response.status_code == 200
    body = response.json()
    assert body["people"] == 1, "one guardian, two children"
    assert body["by_channel"]["email"]["reachable"] == 1


def test_sending(admin_client, grade4, farai, rudo, channels_on, send_now):
    campaign_id = _draft(admin_client, grade4).json()["id"]

    with send_now():
        response = admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")

    assert response.status_code == 200
    assert response.json()["status"] in ("queued", "sent")
    # Celery is eager in tests, so the send has already happened.
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["farai@home.test"]


def test_sending_needs_the_approve_grant(teacher_client, admin_client, grade4, farai):
    """
    ★ BR-MSG-001, the headline. Sending is a stronger act than composing, and
    legacy checked nothing on it at all.
    """
    campaign_id = _draft(admin_client, grade4).json()["id"]

    response = teacher_client.post(f"{BASE}/campaigns/{campaign_id}/send/")
    assert response.status_code == 403


def test_a_teacher_cannot_even_see_campaigns(teacher_client, admin_client, grade4):
    _draft(admin_client, grade4)
    assert teacher_client.get(f"{BASE}/campaigns/").status_code == 403


def test_a_guardian_cannot_compose_a_campaign(guardian_client, grade4):
    response = _draft(guardian_client, grade4)
    assert response.status_code == 403


def test_sending_twice_is_refused(admin_client, grade4, farai, rudo, channels_on):
    campaign_id = _draft(admin_client, grade4).json()["id"]
    admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")

    response = admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_queued"


def test_a_queued_campaign_cannot_be_edited(
    admin_client, grade4, farai, rudo, channels_on
):
    campaign_id = _draft(admin_client, grade4).json()["id"]
    admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")

    response = admin_client.patch(
        f"{BASE}/campaigns/{campaign_id}/", {"title": "Actually, Thursday"},
        format="json",
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "campaign_locked"


def test_a_draft_can_be_edited(admin_client, grade4):
    campaign_id = _draft(admin_client, grade4).json()["id"]

    response = admin_client.patch(
        f"{BASE}/campaigns/{campaign_id}/", {"title": "Actually, Thursday"},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Actually, Thursday"


def test_the_status_cannot_be_set_by_hand(admin_client, grade4):
    """A campaign moves through the service, never by a PATCH."""
    campaign_id = _draft(admin_client, grade4).json()["id"]

    response = admin_client.patch(
        f"{BASE}/campaigns/{campaign_id}/", {"status": "sent"}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["status"] == "draft"


def test_cancelling(admin_client, grade4):
    campaign_id = _draft(admin_client, grade4).json()["id"]

    response = admin_client.post(f"{BASE}/campaigns/{campaign_id}/cancel/")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_the_delivery_report(admin_client, grade4, farai, rudo, channels_on, send_now):
    campaign_id = _draft(admin_client, grade4).json()["id"]
    with send_now():
        admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")

    response = admin_client.get(f"{BASE}/campaigns/{campaign_id}/report/")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["sent"] == 1
    assert body["status"] == "sent"


def test_the_delivery_report_as_csv(
    admin_client, grade4, farai, rudo, channels_on, send_now
):
    campaign_id = _draft(admin_client, grade4).json()["id"]
    with send_now():
        admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")

    response = admin_client.get(f"{BASE}/campaigns/{campaign_id}/report/?export=csv")

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    assert "farai@home.test" in response.content.decode()


def test_the_recipient_list(admin_client, grade4, farai, rudo, channels_on, send_now):
    campaign_id = _draft(admin_client, grade4).json()["id"]
    with send_now():
        admin_client.post(f"{BASE}/campaigns/{campaign_id}/send/")

    response = admin_client.get(f"{BASE}/campaigns/{campaign_id}/recipients/")

    assert response.status_code == 200
    rows = _rows(response)
    assert rows[0]["address"] == "farai@home.test"
    assert rows[0]["status"] == "sent"


def test_automatic_campaigns_are_hidden_by_default(admin_client, grade4):
    """The campaign list is for what people composed, not for event traffic."""
    from apps.messaging.models import CampaignSource

    _draft(admin_client, grade4)
    campaign_service.compose(
        title="Payment received",
        body="<p>x</p>",
        source=CampaignSource.AUTOMATIC,
        event="fee_payment_received",
    )

    assert len(_rows(admin_client.get(f"{BASE}/campaigns/"))) == 1
    assert len(_rows(admin_client.get(f"{BASE}/campaigns/?automatic=true"))) == 2


# --------------------------------------------------------------- ★ the inbox


def test_the_inbox_holds_your_own_messages(
    admin_client, teacher_client, all_staff, tendai, bursar, admin_user,
    channels_on, send_now,
):
    campaign = campaign_service.compose(
        title="Staff notice",
        body="<p>x</p>",
        segments=[all_staff],
        send_in_app=True,
        user=admin_user,
    )
    with send_now():
        campaign_service.queue(campaign=campaign, user=admin_user)

    response = teacher_client.get(f"{BASE}/inbox/")

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["title"] == "Staff notice"
    assert rows[0]["is_read"] is False


def test_marking_an_inbox_message_read(
    teacher_client, all_staff, tendai, admin_user, channels_on, send_now
):
    campaign = campaign_service.compose(
        title="Staff notice", body="<p>x</p>", segments=[all_staff],
        send_in_app=True, user=admin_user,
    )
    with send_now():
        campaign_service.queue(campaign=campaign, user=admin_user)
    row_id = teacher_client.get(f"{BASE}/inbox/").json()[0]["id"]

    response = teacher_client.post(f"{BASE}/inbox/{row_id}/read/")

    assert response.status_code == 200
    assert teacher_client.get(f"{BASE}/inbox/?unread=true").json() == []


def test_you_cannot_read_somebody_elses_message(
    teacher_client, admin_client, all_staff, tendai, bursar, admin_user,
    channels_on, send_now,
):
    campaign = campaign_service.compose(
        title="Staff notice", body="<p>x</p>", segments=[all_staff],
        send_in_app=True, user=admin_user,
    )
    with send_now():
        campaign_service.queue(campaign=campaign, user=admin_user)
    theirs = teacher_client.get(f"{BASE}/inbox/").json()[0]["id"]

    response = admin_client.post(f"{BASE}/inbox/{theirs}/read/")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_yours"


def test_the_unread_badge(
    teacher_client, notice, all_staff, tendai, admin_user, channels_on, send_now
):
    campaign = campaign_service.compose(
        title="Staff notice", body="<p>x</p>", segments=[all_staff],
        send_in_app=True, user=admin_user,
    )
    with send_now():
        campaign_service.queue(campaign=campaign, user=admin_user)

    response = teacher_client.get(f"{BASE}/unread/")

    assert response.status_code == 200
    assert response.json() == {"announcements": 1, "messages": 1, "total": 2}


def test_the_inbox_needs_no_module_grant(librarian_client):
    """Your own messages are yours, whatever else you hold."""
    assert librarian_client.get(f"{BASE}/inbox/").status_code == 200
    assert librarian_client.get(f"{BASE}/unread/").status_code == 200


# -------------------------------------------------------------- ★ channels


def test_reading_the_channel_settings(admin_client):
    response = admin_client.get(f"{BASE}/channels/")

    assert response.status_code == 200
    assert response.json()["sms_provider"] == "disabled"


def test_no_credential_is_ever_returned(admin_client):
    """
    ★ BR-MSG-008. Legacy stored the SMTP password in the database and rendered
    it back into the settings form.
    """
    body = admin_client.get(f"{BASE}/channels/").json()

    for field in body:
        assert "password" not in field
        assert "token" not in field
        assert "secret" not in field
        assert "api_key" not in field


def test_changing_the_channel_settings(admin_client):
    response = admin_client.patch(
        f"{BASE}/channels/",
        {"sms_enabled": True, "sms_provider": "console", "sms_sender_id": "SCHOOL"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["sms_provider_display"] == "Console"


def test_a_teacher_cannot_change_the_channel_settings(teacher_client):
    """
    ★ Legacy's `Smsconfig.php` had one check across eight methods, and the six
    that wrote the gateway credentials had none.
    """
    assert teacher_client.get(f"{BASE}/channels/").status_code == 403
    assert (
        teacher_client.patch(
            f"{BASE}/channels/", {"sms_enabled": True}, format="json"
        ).status_code
        == 403
    )


def test_the_notification_rules(admin_client):
    response = admin_client.get(f"{BASE}/rules/")

    assert response.status_code == 200
    events = {row["event"] for row in _rows(response)}
    assert events == {"fee_payment_received", "learner_absent"}


def test_a_rule_starts_switched_off(admin_client):
    """A school opts in to spending money. Legacy shipped `is_mail` on."""
    row = _rows(admin_client.get(f"{BASE}/rules/"))[0]

    assert row["is_active"] is False
    assert row["channels"] == []


def test_switching_a_rule_on(admin_client):
    rule_id = _rows(admin_client.get(f"{BASE}/rules/"))[0]["id"]

    response = admin_client.patch(
        f"{BASE}/rules/{rule_id}/",
        {"is_active": True, "send_in_app": True},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["channels"] == ["in_app"]


def test_a_rule_cannot_be_created_or_deleted(admin_client):
    """An event exists because code raises it, not because a row was inserted."""
    rule_id = _rows(admin_client.get(f"{BASE}/rules/"))[0]["id"]

    assert admin_client.post(f"{BASE}/rules/", {}, format="json").status_code == 405
    assert admin_client.delete(f"{BASE}/rules/{rule_id}/").status_code == 405


# ------------------------------------------------- audit 2026-12-07 (D-043..D-046)


@pytest.fixture
def last_year_of_grade4(db, seeded, year, grade4, grade5):
    """
    A learner who was in Grade 4 A last year and is in Grade 5 B now, with a
    guardian. Promotion only adds next year's enrolment; last year's stays.
    """
    from apps.accounts.models import Role, User
    from apps.learners.models import Enrolment, Guardian, Learner, LearnerGuardian
    from apps.schoolsettings.models import AcademicYear

    last_year = AcademicYear.objects.create(
        name="2025", start_date=date(2025, 1, 6), end_date=date(2025, 12, 5)
    )
    user = User.objects.create_user(username="msg-old", password="x", user_type="learner")
    user.roles.add(Role.objects.get(code="learner"))
    learner = Learner.objects.create(
        admission_no="ADM-M009", first_name="Kuda", last_name="Old",
        gender="male", email="kuda@school.test", user=user,
    )
    Enrolment.objects.create(learner=learner, academic_year=last_year, class_section=grade4, roll_no="09")
    Enrolment.objects.create(learner=learner, academic_year=year, class_section=grade5, roll_no="09")
    guardian = Guardian.objects.create(first_name="Nyasha", last_name="Old", email="nyasha@home.test")
    LearnerGuardian.objects.create(learner=learner, guardian=guardian, relationship="mother", is_primary=True)
    return learner


def test_a_class_audience_is_this_years_class(rudo, farai, last_year_of_grade4, grade4):
    """
    D-043, BR-MSG-009. "Grade 4 A guardians" reached the families of everyone
    who was ever in Grade 4 A, and last year's pupils still saw its notices.
    """
    from types import SimpleNamespace

    from apps.messaging.models import AudienceKind
    from apps.messaging.services import announcement_service, audience_service

    learners = audience_service.resolve(
        [SimpleNamespace(kind=AudienceKind.CLASS_LEARNERS, class_section=grade4, role=None)]
    )
    guardians = audience_service.resolve(
        [SimpleNamespace(kind=AudienceKind.CLASS_GUARDIANS, class_section=grade4, role=None)]
    )
    assert [p.name for p in learners] == ["Rudo Chikafu"]
    assert [p.name for p in guardians] == ["Farai Chikafu"]

    notice = announcement_service.post(
        title="Grade 4 A trip",
        body="<p>x</p>",
        segments=[{"kind": AudienceKind.CLASS_LEARNERS, "class_section": grade4}],
    )
    assert announcement_service.may_read(rudo.user, notice)
    assert not announcement_service.may_read(last_year_of_grade4.user, notice)


def test_a_teacher_manages_only_their_own_notices(teacher_client, notice):
    """
    D-044, BR-MSG-010. A staff notice posted by the head reaches every
    teacher, and each of them could rewrite it, take it down or read who had
    opened it.
    """
    url = f"{BASE}/announcements/{notice.pk}/"
    listed = {row["id"]: row for row in _rows(teacher_client.get(f"{BASE}/announcements/"))}
    assert listed[notice.pk]["can_manage"] is False
    assert teacher_client.patch(url, {"title": "Cancelled"}, format="json").status_code == 403
    assert teacher_client.post(f"{url}withdraw/").status_code == 403
    assert teacher_client.get(f"{url}readership/").status_code == 403
    notice.refresh_from_db()
    assert notice.title == "Staff briefing Monday"
    assert notice.is_active is True


def test_editing_a_notice_keeps_the_rules_of_posting(admin_client, notice):
    """D-045, BR-MSG-010. An edit could blank the title or end a notice before it starts."""
    url = f"{BASE}/announcements/{notice.pk}/"
    blank = admin_client.patch(url, {"title": "  "}, format="json")
    assert blank.status_code in (400, 409)
    backwards = admin_client.patch(
        url, {"publish_from": "2026-06-10", "publish_until": "2026-06-01"}, format="json"
    )
    assert backwards.status_code == 409
    assert backwards.json()["error"]["code"] == "until_before_from"
    assert admin_client.patch(url, {"title": "Staff briefing Tuesday"}, format="json").status_code == 200


def test_a_campaign_is_delivered_by_one_worker_only(
    monkeypatch, channels_on, farai, grade4_guardians
):
    """
    D-046, BR-MSG-007. Two workers that both read the campaign as queued both
    sent it: the status check and the switch to "sending" were separate steps.
    """
    from apps.messaging.models import Campaign, CampaignStatus

    campaign = campaign_service.compose(
        title="Fees reminder", body="<p>x</p>", segments=[grade4_guardians],
        send_email=True, send_in_app=False,
    )
    campaign_service.queue(campaign=campaign)
    stale = Campaign.objects.get(pk=campaign.pk)
    # Another worker has already claimed it.
    Campaign.objects.filter(pk=campaign.pk).update(status=CampaignStatus.SENDING)

    real_filter = Campaign.objects.filter

    class _Stale:
        def first(self):
            return stale

    def filter_seeing_stale(*args, **kwargs):
        return _Stale() if kwargs == {"pk": campaign.pk} else real_filter(*args, **kwargs)

    monkeypatch.setattr(Campaign.objects, "filter", filter_seeing_stale)
    result = campaign_service.deliver(campaign.pk)

    assert result.get("error") == "not_queued"
    assert mail.outbox == []
