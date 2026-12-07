"""
The notice board.

★ BR-MSG-005. A notice is visible inside its publish window and not outside it.
Legacy collected `publish_date`, validated it as `trim|required`, stored it —
and then never read it. All four reader queries open with

    $date = date('Y-m-d');

and `$date` is used by none of them. A notice written for next term appeared the
moment it was saved.

★ BR-MSG-004. Who can see a notice is decided in one place, in SQL, from typed
audience segments. Legacy's `Notification_model::get()` selected **every** row
and let the controller filter in PHP:

    foreach ($notifications as $key => $value) {
        if ($user_role->name == "Super Admin") { ...assign... }
        elseif ((in_array($role_id, $arr)) || ($value["created_id"] == $user_id)) { ...assign... }
        $data['notificationlist'][$key]["createdby_name"] = ...;   // outside the branch
    }

The last line runs for every row regardless of the test above it, so a notice
the user may not see still creates its entry in the list — the visibility check
decides what the row *contains*, not whether it exists. And `$user_role->name ==
"Super Admin"` compares a role's **display name**, the same defect as module 21:
renaming the role silently changes who can see the board.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.messaging.models import (
    Announcement,
    AnnouncementAudience,
    AnnouncementRead,
    AudienceKind,
)
from apps.messaging.services import audience_service
from apps.messaging.services.audience_service import AudienceError


class AnnouncementError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


@transaction.atomic
def post(
    *,
    title,
    body,
    segments=(),
    notice_date=None,
    publish_from=None,
    publish_until=None,
    user=None,
) -> Announcement:
    if not title.strip():
        raise AnnouncementError("title_required", "A notice needs a title.")
    if not body.strip():
        raise AnnouncementError("body_required", "A notice needs a body.")

    publish_from = publish_from or timezone.localdate()
    if publish_until and publish_until < publish_from:
        raise AnnouncementError(
            "until_before_from",
            "A notice cannot come down before it goes up.",
        )
    if not segments:
        raise AnnouncementError(
            "audience_required", "Say who this notice is for."
        )

    announcement = Announcement.objects.create(
        title=title.strip(),
        body=body,
        notice_date=notice_date or timezone.localdate(),
        publish_from=publish_from,
        publish_until=publish_until,
        created_by=user,
        updated_by=user,
    )
    for segment in segments:
        add_segment(announcement=announcement, **segment)
    return announcement


def add_segment(
    *, announcement, kind, role=None, class_section=None
) -> AnnouncementAudience:
    audience_service.validate_segment(
        kind=kind, role=role, class_section=class_section
    )
    segment, _ = AnnouncementAudience.objects.get_or_create(
        announcement=announcement, kind=kind, role=role, class_section=class_section
    )
    return segment


def may_manage(user, announcement) -> bool:
    """
    BR-MSG-010. Editing, withdrawing and reading the readership of a notice is
    for whoever posted it, or for somebody who runs the board. A notice posted
    to you is yours to read, not to change.
    """
    return manages_board(user) or (
        announcement.created_by_id is not None and announcement.created_by_id == user.pk
    )


def check_edit(*, announcement, changes):
    """BR-MSG-010. An edit keeps the rules a notice was posted under."""
    if "title" in changes and not changes["title"].strip():
        raise AnnouncementError("title_required", "A notice needs a title.")
    if "body" in changes and not changes["body"].strip():
        raise AnnouncementError("body_required", "A notice needs a body.")
    publish_from = changes.get("publish_from", announcement.publish_from)
    publish_until = changes.get("publish_until", announcement.publish_until)
    if publish_until and publish_from and publish_until < publish_from:
        raise AnnouncementError(
            "until_before_from", "A notice cannot come down before it goes up."
        )


def withdraw(*, announcement, user=None) -> Announcement:
    """Take a notice down without destroying the record that it was posted."""
    if not announcement.is_active:
        raise AnnouncementError(
            "already_withdrawn", f"{announcement.title} is already down."
        )
    announcement.is_active = False
    announcement.updated_by = user
    announcement.save(update_fields=["is_active", "updated_by", "updated_at"])
    return announcement


# ------------------------------------------------------------- who sees what


def _audience_filter(user) -> Q:
    """
    The audience clauses this person satisfies.

    Built as a single `Q` so the decision happens in SQL, once, rather than in
    a PHP loop over every row in the table.
    """
    clauses = Q(pk__in=[])  # nothing, unless something below widens it

    role_ids = list(user.roles.values_list("id", flat=True))
    staff = getattr(user, "staff_profile", None)
    learner = getattr(user, "learner_profile", None)
    guardian = getattr(user, "guardian_profile", None)

    if staff is not None:
        clauses |= Q(audience__kind=AudienceKind.ALL_STAFF)
        if role_ids:
            clauses |= Q(
                audience__kind=AudienceKind.STAFF_ROLE,
                audience__role_id__in=role_ids,
            )

    if learner is not None:
        clauses |= Q(audience__kind=AudienceKind.ALL_LEARNERS)
        section_ids = list(
            # BR-MSG-009: this year's class only, not every class ever joined.
            learner.enrolments.filter(
                is_active=True, academic_year__is_current=True
            ).values_list(
                "class_section_id", flat=True
            )
        )
        if section_ids:
            clauses |= Q(
                audience__kind=AudienceKind.CLASS_LEARNERS,
                audience__class_section_id__in=section_ids,
            )

    if guardian is not None:
        clauses |= Q(audience__kind=AudienceKind.ALL_GUARDIANS)
        section_ids = list(
            guardian.learner_links.filter(
                learner__is_active=True,
                learner__enrolments__is_active=True,
                learner__enrolments__academic_year__is_current=True,
            ).values_list("learner__enrolments__class_section_id", flat=True)
        )
        if section_ids:
            clauses |= Q(
                audience__kind=AudienceKind.CLASS_GUARDIANS,
                audience__class_section_id__in=section_ids,
            )

    return clauses


def manages_board(user) -> bool:
    """
    Running the board is a stronger grant than posting to it.

    A teacher holds `change` so they can edit and withdraw their **own** notice;
    that must not also hand them every notice posted to every other class's
    guardians. `delete` is the administrator's grant.
    """
    return bool(
        getattr(user, "is_authenticated", False)
        and (
            user.is_superuser
            or user.has_module_action("messaging.announcement", "delete")
        )
    )


def visible_to(user, *, on=None, include_unpublished=False):
    """
    ★ The one place that decides who sees a notice.

    `include_unpublished` widens the answer for somebody who runs the board, so
    a withdrawn or future notice still appears on the screen they manage it
    from. It does nothing for a reader.
    """
    on = on or timezone.localdate()
    manages = manages_board(user)

    queryset = Announcement.objects.all()
    if not (manages and include_unpublished):
        queryset = queryset.filter(is_active=True, publish_from__lte=on).filter(
            Q(publish_until__isnull=True) | Q(publish_until__gte=on)
        )

    if not getattr(user, "is_authenticated", False):
        return queryset.none()

    if manages:
        return queryset.distinct()

    # "...or you posted it" — the one clause legacy got right
    # (`$value["created_id"] == $user_id`), kept.
    return queryset.filter(_audience_filter(user) | Q(created_by=user)).distinct()


def with_read_state(queryset, user):
    """Annotate each notice with whether this person has read it."""
    return queryset.annotate(
        is_read=Exists(
            AnnouncementRead.objects.filter(announcement=OuterRef("pk"), user=user)
        )
    )


def may_read(user, announcement, *, on=None) -> bool:
    return visible_to(user, on=on).filter(pk=announcement.pk).exists()


def mark_read(*, announcement, user):
    """
    ★ BR-MSG-006. One reader, one notice, once.

    Legacy's `updateStatusforStaff()` looked the existing read up by `parent_id`
    and inserted `staff_id`, so the check never matched and every click added
    another row to `read_notification`.
    """
    read, _ = AnnouncementRead.objects.get_or_create(
        announcement=announcement, user=user
    )
    return read


def unread_count(user, *, on=None) -> int:
    return (
        visible_to(user, on=on)
        .exclude(reads__user=user)
        .distinct()
        .count()
    )


def readership(announcement) -> dict:
    """How many of the people it was posted to have opened it."""
    people = audience_service.resolve(announcement.audience.all())
    with_logins = [person for person in people if person.user_id is not None]
    read_ids = set(
        AnnouncementRead.objects.filter(announcement=announcement).values_list(
            "user_id", flat=True
        )
    )
    read = sum(1 for person in with_logins if person.user_id in read_ids)

    return {
        "announcement": announcement.pk,
        "title": announcement.title,
        "audience": len(people),
        "with_logins": len(with_logins),
        "read": read,
        "unread": len(with_logins) - read,
        "read_pct": round(read / len(with_logins) * 100, 1) if with_logins else 0.0,
    }
