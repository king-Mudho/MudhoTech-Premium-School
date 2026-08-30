"""
The notice board, and resolving an audience.

Legacy filtered the board in PHP after selecting every row, compared a role by
its display name, never read the publish date it insisted on collecting, and
recorded a staff read by looking it up in the wrong column.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.messaging.models import (
    Announcement,
    AnnouncementRead,
    AudienceKind,
    RecipientKind,
)
from apps.messaging.services import announcement_service, audience_service
from apps.messaging.services.announcement_service import AnnouncementError
from apps.messaging.services.audience_service import AudienceError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------- ★ resolving people


def test_a_guardian_with_two_children_is_one_person(farai, sibling, grade4_guardians):
    """
    ★ BR-MSG-003 — the case legacy got wrong.

    `send_group()` walked the **student** table and read `guardian_email` off
    each row, so a guardian with two children got two copies of the same
    message at the same address.
    """
    from apps.messaging.models import CampaignAudience

    segment = CampaignAudience(
        kind=AudienceKind.CLASS_GUARDIANS,
        class_section=grade4_guardians["class_section"],
    )
    people = audience_service.resolve([segment])

    assert [person.name for person in people] == ["Farai Chikafu"]


def test_somebody_in_two_segments_is_one_person(tendai, teacher_role):
    from apps.messaging.models import CampaignAudience

    segments = [
        CampaignAudience(kind=AudienceKind.ALL_STAFF),
        CampaignAudience(kind=AudienceKind.STAFF_ROLE, role=teacher_role),
    ]
    people = audience_service.resolve(segments)

    assert len(people) == 1
    assert people[0].kind == RecipientKind.STAFF


def test_a_role_segment_narrows(tendai, bursar, teacher_role):
    from apps.messaging.models import CampaignAudience

    everyone = audience_service.resolve(
        [CampaignAudience(kind=AudienceKind.ALL_STAFF)]
    )
    teachers = audience_service.resolve(
        [CampaignAudience(kind=AudienceKind.STAFF_ROLE, role=teacher_role)]
    )

    assert len(everyone) == 2
    assert [person.name for person in teachers] == ["Tendai Moyo"]


def test_a_class_segment_narrows(rudo, tapiwa, grade4):
    from apps.messaging.models import CampaignAudience

    people = audience_service.resolve(
        [CampaignAudience(kind=AudienceKind.CLASS_LEARNERS, class_section=grade4)]
    )
    assert [person.name for person in people] == ["Rudo Chikafu"]


def test_addresses_come_across(tendai):
    from apps.messaging.models import CampaignAudience

    person = audience_service.resolve(
        [CampaignAudience(kind=AudienceKind.ALL_STAFF)]
    )[0]

    assert person.email == "tendai@school.test"
    assert person.phone == "+263771000001"


def test_a_role_segment_needs_a_role():
    with pytest.raises(AudienceError) as exc:
        audience_service.validate_segment(kind=AudienceKind.STAFF_ROLE)
    assert exc.value.code == "role_required"


def test_a_class_segment_needs_a_class_section():
    with pytest.raises(AudienceError) as exc:
        audience_service.validate_segment(kind=AudienceKind.CLASS_LEARNERS)
    assert exc.value.code == "class_section_required"


def test_a_role_on_a_class_segment_is_a_mistake(teacher_role, grade4):
    with pytest.raises(AudienceError) as exc:
        audience_service.validate_segment(
            kind=AudienceKind.CLASS_LEARNERS,
            role=teacher_role,
            class_section=grade4,
        )
    assert exc.value.code == "role_not_applicable"


def test_an_unknown_audience_is_refused():
    with pytest.raises(AudienceError) as exc:
        audience_service.validate_segment(kind="everyone_everywhere")
    assert exc.value.code == "unknown_audience"


# ------------------------------------------------------- ★ the publish window


def test_a_future_notice_is_not_shown(admin_user, tendai, all_staff):
    """
    ★ BR-MSG-005. Legacy validated `publish_date` as required, stored it, and
    then opened every reader query with an unused `$date = date('Y-m-d');`.
    """
    announcement = announcement_service.post(
        title="Next term's calendar",
        body="<p>Later.</p>",
        segments=[all_staff],
        publish_from=timezone.localdate() + timedelta(days=7),
        user=admin_user,
    )

    assert not announcement.is_published
    assert not announcement_service.may_read(tendai.user, announcement)


def test_an_expired_notice_is_not_shown(admin_user, tendai, all_staff):
    announcement = announcement_service.post(
        title="Last term's calendar",
        body="<p>Over.</p>",
        segments=[all_staff],
        publish_from=timezone.localdate() - timedelta(days=30),
        publish_until=timezone.localdate() - timedelta(days=1),
        user=admin_user,
    )

    assert not announcement.is_published
    assert not announcement_service.may_read(tendai.user, announcement)


def test_a_current_notice_is_shown(admin_user, tendai, all_staff):
    announcement = announcement_service.post(
        title="This week",
        body="<p>Now.</p>",
        segments=[all_staff],
        publish_from=timezone.localdate() - timedelta(days=1),
        publish_until=timezone.localdate() + timedelta(days=1),
        user=admin_user,
    )

    assert announcement.is_published
    assert announcement_service.may_read(tendai.user, announcement)


def test_a_notice_cannot_come_down_before_it_goes_up(admin_user, all_staff):
    with pytest.raises(AnnouncementError) as exc:
        announcement_service.post(
            title="Backwards",
            body="<p>x</p>",
            segments=[all_staff],
            publish_from=timezone.localdate(),
            publish_until=timezone.localdate() - timedelta(days=1),
            user=admin_user,
        )
    assert exc.value.code == "until_before_from"


def test_a_notice_needs_an_audience(admin_user):
    """A notice for nobody is a mistake, not an empty query."""
    with pytest.raises(AnnouncementError) as exc:
        announcement_service.post(
            title="To nobody", body="<p>x</p>", segments=[], user=admin_user
        )
    assert exc.value.code == "audience_required"


def test_withdrawing_takes_it_down_without_deleting_it(
    admin_user, notice, tendai
):
    announcement_service.withdraw(announcement=notice, user=admin_user)
    notice.refresh_from_db()

    assert not notice.is_published
    assert not announcement_service.may_read(tendai.user, notice)
    assert Announcement.objects.filter(pk=notice.pk).exists()


def test_a_notice_cannot_be_withdrawn_twice(admin_user, notice):
    announcement_service.withdraw(announcement=notice, user=admin_user)
    with pytest.raises(AnnouncementError) as exc:
        announcement_service.withdraw(announcement=notice, user=admin_user)
    assert exc.value.code == "already_withdrawn"


# ---------------------------------------------------------- ★ who sees what


def test_staff_see_a_staff_notice(notice, tendai, rudo):
    assert announcement_service.may_read(tendai.user, notice)
    assert not announcement_service.may_read(rudo.user, notice)


def test_a_class_notice_reaches_that_class(
    admin_user, grade4_learners, rudo, tapiwa, tendai
):
    announcement = announcement_service.post(
        title="Grade 4 outing",
        body="<p>Friday.</p>",
        segments=[grade4_learners],
        user=admin_user,
    )

    assert announcement_service.may_read(rudo.user, announcement)
    # Tapiwa is in Grade 5 and has no login; the teacher is not a learner.
    assert not announcement_service.may_read(tendai.user, announcement)


def test_a_guardian_notice_reaches_the_guardian(
    admin_user, grade4_guardians, farai, rudo
):
    announcement = announcement_service.post(
        title="Grade 4 parents' evening",
        body="<p>Thursday.</p>",
        segments=[grade4_guardians],
        user=admin_user,
    )

    assert announcement_service.may_read(farai.user, announcement)
    assert not announcement_service.may_read(rudo.user, announcement)


def test_an_anonymous_caller_sees_nothing(notice):
    from django.contrib.auth.models import AnonymousUser

    assert announcement_service.visible_to(AnonymousUser()).count() == 0


def test_someone_who_runs_the_board_sees_everything(admin_user, notice):
    assert announcement_service.visible_to(admin_user).count() == 1

    announcement_service.withdraw(announcement=notice, user=admin_user)
    assert (
        announcement_service.visible_to(
            admin_user, include_unpublished=True
        ).count()
        == 1
    )
    assert announcement_service.visible_to(admin_user).count() == 0


def test_the_reader_flag_does_not_widen_a_readers_view(notice, tendai, rudo):
    """`include_unpublished` is a manager's filter, not a way in."""
    assert (
        announcement_service.visible_to(rudo.user, include_unpublished=True).count()
        == 0
    )


# ------------------------------------------------------------- ★ read state


def test_a_read_is_recorded_once(notice, tendai):
    """
    ★ BR-MSG-006. Legacy's `updateStatusforStaff()` checked for an existing
    read by `parent_id` and inserted `staff_id`, so the check never matched and
    every click appended another row.
    """
    for _ in range(3):
        announcement_service.mark_read(announcement=notice, user=tendai.user)

    assert AnnouncementRead.objects.filter(announcement=notice).count() == 1


def test_two_people_read_separately(notice, tendai, bursar):
    announcement_service.mark_read(announcement=notice, user=tendai.user)
    announcement_service.mark_read(announcement=notice, user=bursar.user)

    assert AnnouncementRead.objects.filter(announcement=notice).count() == 2


def test_the_unread_count(notice, tendai):
    assert announcement_service.unread_count(tendai.user) == 1

    announcement_service.mark_read(announcement=notice, user=tendai.user)
    assert announcement_service.unread_count(tendai.user) == 0


def test_the_unread_count_ignores_notices_not_for_you(notice, rudo):
    assert announcement_service.unread_count(rudo.user) == 0


def test_the_unread_count_ignores_unpublished_notices(
    admin_user, tendai, all_staff
):
    announcement_service.post(
        title="Later",
        body="<p>x</p>",
        segments=[all_staff],
        publish_from=timezone.localdate() + timedelta(days=3),
        user=admin_user,
    )
    assert announcement_service.unread_count(tendai.user) == 0


def test_readership(notice, tendai, bursar):
    announcement_service.mark_read(announcement=notice, user=tendai.user)

    result = announcement_service.readership(notice)

    assert result["audience"] == 2
    assert result["with_logins"] == 2
    assert result["read"] == 1
    assert result["unread"] == 1
    assert result["read_pct"] == 50.0


def test_readership_of_a_notice_nobody_has_read(notice, tendai):
    result = announcement_service.readership(notice)

    assert result["read"] == 0
    assert result["read_pct"] == 0.0
