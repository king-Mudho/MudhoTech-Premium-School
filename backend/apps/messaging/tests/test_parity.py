"""
Functional parity — Messages.

Legacy split this module in two and made the same mistake in both halves: the
permission check sat on the screen, never on the act.

★ **`admin/Mailsms.php` carries 1 check across 9 methods, and it is on
`compose()`** — the method that renders the form. `send_individual()`,
`send_group()` and `send_class()`, the three that actually email and text every
learner, guardian and staff member, have **no check at all**. SMS costs money
per message.

★ **`Mailsms::edit()` and `::delete()` are the vehicle controller,
copy-pasted:**

    public function edit($id) {
        $data['title'] = 'Add Vehicle';
        $editvehicle   = $this->vehicle_model->get($id);
        ...
        $this->vehicle_model->add($data);
    }

    public function delete($id) {
        $data['title'] = 'Fees Master List';
        $this->vehicle_model->remove($id);
    }

`admin/mailsms/delete/{id}` destroys a **vehicle**, unguarded. The two titles
record the copy-paste twice over.

★ **`send_group()` stores `'group_list' => json_encode(array())`** — a
hardcoded empty array — so a school could message every parent it had and keep
no record of who received it.

★ **The visibility columns are `varchar(10)` compared case-inconsistently.**
`getNotificationForStudent` tests `visible_student='Yes'`;
`getUnreadStaffNotification` tests `visible_staff='yes'` — in the same file,
against columns defaulting to `'no'`, written as `'Yes'`. Only MySQL's
case-insensitive default collation makes any of it work.

★ **`updateStatusforStaff()` looks up `parent_id` and inserts `staff_id`**, so
the duplicate check never matches and every click adds a row.

★ **The publish date is collected, validated, stored and never read.** Four
reader queries open with `$date = date('Y-m-d');` and none of them use `$date`.

Each test states the decision — Preserve, Improve or Deprecate — and proves the
decision, not the legacy behaviour.
"""

from datetime import date, timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.messaging.models import (
    Announcement,
    AnnouncementRead,
    AudienceKind,
    Campaign,
    CampaignRecipient,
    CampaignStatus,
    Channel,
    ChannelSettings,
    DeliveryStatus,
)
from apps.messaging.services import announcement_service, campaign_service

pytestmark = pytest.mark.django_db

BASE = "/api/v1/messages"


# ------------------------------------------------- ★ the unguarded send


def test_parity_sending_is_permissioned(teacher_client, admin_client, grade4, farai):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    `admin/Mailsms.php`: 1 check across 9 methods, on `compose()`. The three
    methods that send had none, so anybody who could reach the admin area could
    email and text the whole school.

    Here sending needs `approve` on `messaging.campaign` — a stronger grant than
    composing a draft, because a blast costs money and cannot be recalled.
    """
    campaign_id = admin_client.post(
        f"{BASE}/campaigns/",
        {
            "title": "Fees are due",
            "body": "<p>x</p>",
            "segments": [{"kind": "class_guardians", "class_section": grade4.pk}],
            "send_email": True,
        },
        format="json",
    ).json()["id"]

    assert teacher_client.post(
        f"{BASE}/campaigns/{campaign_id}/send/"
    ).status_code == 403
    assert len(mail.outbox) == 0


def test_parity_the_gate_is_on_the_act_not_the_form(teacher_client, admin_client, grade4):
    """
    ★ **Deprecate** MKS. There is no "compose screen" endpoint to gate instead
    of the send — every campaign endpoint carries the same module, and the
    action map raises the bar for `send` alone.
    """
    from apps.messaging.views import CampaignViewSet

    assert CampaignViewSet.permission_module == "messaging.campaign"
    assert CampaignViewSet.permission_action_map["send"] == "approve"
    # A teacher cannot even list them.
    assert teacher_client.get(f"{BASE}/campaigns/").status_code == 403


def test_parity_there_is_no_endpoint_that_deletes_a_vehicle():
    """
    ★ **Deprecate** MKS. `Mailsms::delete($id)` called
    `$this->vehicle_model->remove($id)` — unguarded — so
    `admin/mailsms/delete/{id}` destroyed a vehicle from the fleet.

    The messaging app does not import the fleet app at all.
    """
    import apps.messaging.views as views
    from apps.messaging.views import CampaignViewSet

    source = open(views.__file__, encoding="utf-8").read()
    assert "vehicle" not in source.lower()
    assert "fleet" not in source.lower()

    # And a campaign cannot be deleted through the API at any address.
    assert "delete" not in CampaignViewSet.http_method_names


# --------------------------------------------------- ★ the recipient record


def test_parity_every_recipient_is_recorded(
    admin_user, grade4_guardians, farai, rudo, channels_on
):
    """
    ★ **Deprecate** MKS. `send_group()` wrote
    `'group_list' => json_encode(array())` — a hardcoded empty array — while
    `send_individual()` and `send_class()` did store `user_list`. A school could
    blast every parent it had and afterwards have no idea who received it.
    """
    campaign = campaign_service.compose(
        title="Fees are due",
        body="<p>x</p>",
        segments=[grade4_guardians],
        send_email=True,
        send_in_app=False,
        user=admin_user,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    row = campaign.recipients.get()
    assert row.name == "Farai Chikafu"
    assert row.address == "farai@home.test"
    assert row.status == DeliveryStatus.SENT
    assert row.sent_at is not None


def test_parity_a_campaign_reports_what_happened_not_success(
    admin_user, grade4_guardians, farai, rudo, channels_on, monkeypatch
):
    """
    ★ **Deprecate** MKS. Legacy ignored the return of `send_mail()` and
    `sendSMS()` and finished with

        echo json_encode(array('status' => 0, 'msg' => "Message sent successfully"));

    unconditionally — including when `$this->mail_config` was empty and nothing
    had been attempted.
    """
    from apps.messaging.services import gateways

    monkeypatch.setattr(
        gateways, "send_email", lambda **kw: gateways.Result(False, "Rejected")
    )

    campaign = campaign_service.compose(
        title="Fees are due", body="<p>x</p>", segments=[grade4_guardians],
        send_email=True, send_in_app=False, user=admin_user,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    assert campaign.status == CampaignStatus.FAILED
    assert campaign.recipients.get().error == "Rejected"


def test_parity_a_guardian_is_resolved_once(
    admin_user, grade4_guardians, farai, sibling, rudo, channels_on
):
    """
    ★ **Deprecate** MKS. `send_group()` never reads a guardian table — it walks
    `students` and takes `guardian_email` off each row — so a guardian with two
    children was mailed twice at the same address.
    """
    campaign = campaign_service.compose(
        title="Fees are due", body="<p>x</p>", segments=[grade4_guardians],
        send_email=True, send_in_app=False, user=admin_user,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    assert campaign.recipients.count() == 1
    assert len(mail.outbox) == 1


def test_parity_sending_happens_on_a_worker(admin_user, grade4_guardians, farai, rudo):
    """
    **Improve** MKS. Legacy looped over recipients inside the HTTP request. A
    blast to the whole school was thousands of synchronous network calls in one
    page load.
    """
    from apps.messaging import tasks

    assert hasattr(tasks, "run_campaign")
    campaign = campaign_service.compose(
        title="x", body="<p>x</p>", segments=[grade4_guardians],
        send_email=True, send_in_app=False, user=admin_user,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)

    # Queued, with the rows written — the worker has not run yet.
    campaign.refresh_from_db()
    assert campaign.status == CampaignStatus.QUEUED
    assert campaign.recipients.exists()


def test_parity_the_cost_is_knowable_before_it_is_paid(
    admin_user, grade4_guardians, farai, sibling, rudo, channels_on
):
    """
    **Improve** MKS. Legacy resolved recipients only while sending, so how many
    messages a blast would cost could not be asked in advance.
    """
    campaign = campaign_service.compose(
        title="x", body="<p>x</p>", segments=[grade4_guardians],
        send_sms=True, send_in_app=False, user=admin_user,
    )
    result = campaign_service.preview(campaign)

    assert result["people"] == 1
    assert result["by_channel"][Channel.SMS]["reachable"] == 1
    assert campaign.recipients.count() == 0, "a preview sends nothing"


# ------------------------------------------------ ★ the collation accident


def test_parity_visibility_is_typed_not_a_varchar_flag(
    admin_user, all_staff, grade4_learners, rudo, tendai
):
    """
    ★ **Deprecate** MKS. `send_notification` carried three `varchar(10)` columns
    defaulting to `'no'`, written as `'Yes'`, and read back as `'Yes'` in two
    queries and `'yes'` in a third — in the same model file. Only MySQL's
    case-insensitive default collation made any of it work.

    Here an audience is a set of typed rows against real foreign keys, and there
    is no spelling to get wrong.
    """
    announcement = announcement_service.post(
        title="Two audiences",
        body="<p>x</p>",
        segments=[all_staff, grade4_learners],
        user=admin_user,
    )

    kinds = set(announcement.audience.values_list("kind", flat=True))
    assert kinds == {AudienceKind.ALL_STAFF, AudienceKind.CLASS_LEARNERS}

    field = Announcement._meta.get_field("is_active")
    from django.db import models

    assert isinstance(field, models.BooleanField), "not a varchar(255)"


def test_parity_visibility_expresses_one_class(
    admin_user, grade4_learners, rudo, tapiwa
):
    """
    **Improve** MKS. Three booleans — student, staff, parent — could not say
    "Grade 4 only" or "the guardians of Grade 4", which is most of what a school
    wants to say. `notification_roles` existed but applied to staff alone.
    """
    announcement = announcement_service.post(
        title="Grade 4 outing", body="<p>x</p>",
        segments=[grade4_learners], user=admin_user,
    )

    assert announcement_service.may_read(rudo.user, announcement)
    assert tapiwa.user is None or not announcement_service.may_read(
        tapiwa.user, announcement
    )


def test_parity_the_role_is_a_key_not_a_display_name(
    admin_user, teacher_role, tendai, notice
):
    """
    ★ **Deprecate** MKS. `Notification::index()` decided the Super Admin case
    with `$user_role->name == "Super Admin"` — a comparison on the role's
    **display name**, the same defect as module 21. Renaming the role silently
    changed who could see the board.
    """
    from apps.messaging.models import AnnouncementAudience

    announcement = announcement_service.post(
        title="Teachers only", body="<p>x</p>",
        segments=[{"kind": AudienceKind.STAFF_ROLE, "role": teacher_role}],
        user=admin_user,
    )
    segment = announcement.audience.get()
    assert segment.role_id == teacher_role.pk

    # Renaming the role changes nothing about who can read it.
    teacher_role.name = "Educator"
    teacher_role.save()
    assert announcement_service.may_read(tendai.user, announcement)


def test_parity_the_filter_happens_in_sql(admin_user, grade5, rudo, learner_client):
    """
    ★ **Deprecate** MKS. `Notification_model::get()` selected every row and the
    controller filtered in PHP — and the line setting `createdby_name` sat
    *outside* the visibility branch, so a notice the reader could not see still
    produced its entry in the list.

    Here a reader's queryset never contains the row at all.
    """
    announcement_service.post(
        title="Grade 5 only", body="<p>x</p>",
        segments=[{"kind": AudienceKind.CLASS_LEARNERS, "class_section": grade5}],
        user=admin_user,
    )

    assert Announcement.objects.count() == 1
    assert announcement_service.visible_to(rudo.user).count() == 0

    body = learner_client.get(f"{BASE}/announcements/").json()
    assert body["results"] == []


# --------------------------------------------------- ★ the read that duplicated


def test_parity_a_read_is_recorded_once(notice, tendai):
    """
    ★ **Deprecate** MKS.

        public function updateStatusforStaff($notification_id, $staff_id) {
            $this->db->where('notification_id', $notification_id);
            $this->db->where('parent_id', $staff_id);      // parent_id
            ...
            $data = array('notification_id' => ..., 'staff_id' => $staff_id);

    It queried `parent_id` and inserted `staff_id`, so the duplicate check never
    matched a staff read and every click appended another row. It is
    `updateStatusforParent` copy-pasted with only the insert changed.

    Here the pair is unique at the database level.
    """
    from django.db import IntegrityError, transaction

    announcement_service.mark_read(announcement=notice, user=tendai.user)
    announcement_service.mark_read(announcement=notice, user=tendai.user)
    assert AnnouncementRead.objects.count() == 1

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            AnnouncementRead.objects.create(announcement=notice, user=tendai.user)


def test_parity_a_read_names_one_person_not_three_columns(notice, tendai):
    """
    **Improve** MKS. `read_notification` had `student_id`, `parent_id` and
    `staff_id`, all nullable, none a foreign key, with nothing saying exactly
    one should be set.
    """
    announcement_service.mark_read(announcement=notice, user=tendai.user)
    read = AnnouncementRead.objects.get()

    assert read.user == tendai.user
    field_names = {f.name for f in AnnouncementRead._meta.get_fields()}
    assert "student_id" not in field_names
    assert "parent_id" not in field_names
    assert "staff_id" not in field_names


# ----------------------------------------------- ★ the date nobody ever read


def test_parity_the_publish_date_is_honoured(admin_user, all_staff, tendai):
    """
    ★ **Deprecate** MKS. `publish_date` was collected, validated
    `trim|required`, and stored. Every reader query then opened with

        $date = date('Y-m-d');

    and never used it. A notice written for next term appeared immediately.
    """
    future = announcement_service.post(
        title="Next term", body="<p>x</p>", segments=[all_staff],
        publish_from=timezone.localdate() + timedelta(days=30),
        user=admin_user,
    )

    assert future.publish_from > timezone.localdate()
    assert not future.is_published
    assert announcement_service.visible_to(tendai.user).count() == 0


def test_parity_a_notice_can_come_down(admin_user, all_staff, tendai):
    """
    **Improve** MKS. `send_notification.is_active varchar(255) DEFAULT 'no'` was
    written on insert and read by **no query in the codebase** — the same dead
    column as module 24's `contents.is_active`. A notice, once posted, stayed up
    forever unless it was deleted.
    """
    announcement = announcement_service.post(
        title="This week", body="<p>x</p>", segments=[all_staff],
        publish_until=timezone.localdate() + timedelta(days=2),
        user=admin_user,
    )
    assert announcement.is_published

    announcement_service.withdraw(announcement=announcement, user=admin_user)
    assert not announcement.is_published
    assert Announcement.objects.filter(pk=announcement.pk).exists()


# ------------------------------------------------------- ★ the credentials


def test_parity_no_credential_is_stored(db, seeded):
    """
    ★ **Deprecate** MKS. `emailconfig.smtp_password` and `smsconfig.password`
    held the SMTP password and every gateway API token in plain text, and
    `Emailconfig::index()` rendered the stored password back into an HTML input.

    `ChannelSettings` has no credential field. They come from the environment.
    """
    fields = {f.name for f in ChannelSettings._meta.get_fields()}

    for forbidden in ("password", "api_id", "api_key", "token", "secret"):
        assert not any(forbidden in name for name in fields), forbidden


def test_parity_the_gateway_writers_are_permissioned(teacher_client, admin_client):
    """
    ★ **Deprecate** MKS. `Smsconfig.php` carried **1 check across 8 methods** —
    on `index()` — while `twilio()`, `clickatell()`, `custom()`, `msgnineone()`,
    `smscountry()` and `textlocal()`, the six that *write* the gateway
    configuration, had none. Anybody in the admin area could repoint the
    school's SMS.
    """
    assert teacher_client.patch(
        f"{BASE}/channels/", {"sms_provider": "http"}, format="json"
    ).status_code == 403
    assert admin_client.patch(
        f"{BASE}/channels/", {"sms_provider": "console"}, format="json"
    ).status_code == 200


def test_parity_a_missing_credential_is_reported_not_hidden(
    admin_user, all_staff, tendai, channels_on, monkeypatch
):
    """
    **Improve** MKS. With no gateway configured, legacy still answered
    "Message sent successfully".
    """
    from apps.messaging.models import SmsProvider

    monkeypatch.delenv("SMS_HTTP_URL", raising=False)
    channels_on.sms_provider = SmsProvider.HTTP
    channels_on.save()

    campaign = campaign_service.compose(
        title="x", body="<p>x</p>", segments=[all_staff],
        send_sms=True, send_in_app=False, user=admin_user,
    )
    campaign_service.queue(campaign=campaign, user=admin_user)
    campaign_service.deliver(campaign.pk)

    campaign.refresh_from_db()
    assert campaign.status == CampaignStatus.FAILED
    assert "SMS_HTTP_URL" in campaign.recipients.get().error


# ------------------------------------------------------- ★ the legacy tables


def test_parity_the_legacy_tables_carry_no_data():
    """
    **Deprecate** MKS — recorded, not asserted against a live database.

    `messages` is **empty** in every production dump examined, and
    `send_notification` holds exactly **one row**: the vendor's sample, "New
    Software Update Launch", dated 2022-11-24, whose body is help text about
    adding an income record. `notification_roles` holds its two matching rows
    and `read_notification` two.

    So the module was shipped and never used. There is no migration source and
    no parity baseline, which is why the tests above assert the recorded
    decision rather than replicating legacy behaviour.

    This is the sixth consecutive module in that position — Medical, Sport,
    Discipline, Certificates, Download Center, Messages — which continues to
    matter for the data-migration estimate.
    """
    assert Campaign.objects.count() == 0
    assert Announcement.objects.count() == 0
    assert CampaignRecipient.objects.count() == 0
