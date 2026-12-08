"""
Turning an audience into a list of people, once each.

★ BR-MSG-003. Legacy resolved recipients by appending to `$user_array` inside a
loop over the selected groups, with no deduplication anywhere:

    foreach ($userlisting as $users_key => $users_value) {
        if ($users_value == "student") {
            $student_array = $this->student_model->get();
            foreach (...) { $user_array[] = array('email' => $student_value['email'], ...); }
        } else if ($users_value == "parent") {
            $parent_array = $this->student_model->get();      // the same table again
            foreach (...) { $user_array[] = array('email' => $parent_value['guardian_email'], ...); }
        }
    }

Selecting both "student" and "parent" walked the **student** table twice —
`send_group()` never reads a guardian table at all, it reads
`students.guardian_email` — so a family got two messages, and a learner whose
address of record was their guardian's got the same message twice at the same
address. Somebody holding two selected roles was emailed once per role.
"""

from __future__ import annotations

from dataclasses import dataclass

from apps.messaging.models import AudienceKind, RecipientKind


@dataclass(frozen=True)
class Person:
    """
    One resolved person, with the addresses we hold for them.

    Identity is `(kind, pk)`, so the same guardian reached through two children
    is one person. Addresses are deduplicated separately, per channel, because
    two different people can legitimately share one address and only one message
    should go to it.
    """

    kind: str
    pk: int
    name: str
    email: str = ""
    phone: str = ""
    user_id: int | None = None

    @property
    def key(self):
        return (self.kind, self.pk)

    def address_for(self, channel) -> str:
        from apps.messaging.models import Channel

        if channel == Channel.EMAIL:
            return (self.email or "").strip()
        if channel == Channel.SMS:
            return (self.phone or "").strip()
        return ""


class AudienceError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def validate_segment(*, kind, role=None, class_section=None):
    """A segment that names nothing reaches nobody, and is a mistake, not a query."""
    from apps.messaging.models import CLASS_SEGMENTS, ROLE_SEGMENTS

    if kind not in AudienceKind.values:
        raise AudienceError("unknown_audience", f"{kind} is not an audience.")
    if kind in ROLE_SEGMENTS and role is None:
        raise AudienceError(
            "role_required", "Say which role this segment means."
        )
    if kind in CLASS_SEGMENTS and class_section is None:
        raise AudienceError(
            "class_section_required", "Say which class-section this segment means."
        )
    if kind not in ROLE_SEGMENTS and role is not None:
        raise AudienceError(
            "role_not_applicable", f"A '{kind}' segment does not take a role."
        )
    if kind not in CLASS_SEGMENTS and class_section is not None:
        raise AudienceError(
            "class_section_not_applicable",
            f"A '{kind}' segment does not take a class-section.",
        )


# ----------------------------------------------------------------- per segment


def _staff(role=None):
    from apps.staff.models import StaffProfile

    queryset = StaffProfile.objects.filter(is_active=True).select_related("user")
    if role is not None:
        queryset = queryset.filter(user__roles=role)
    return [
        Person(
            kind=RecipientKind.STAFF,
            pk=profile.pk,
            name=profile.user.full_name or profile.user.get_username(),
            email=profile.user.email or "",
            phone=profile.contact_no,
            user_id=profile.user_id,
        )
        for profile in queryset.distinct()
    ]


def _learners(class_section=None):
    from apps.learners.models import Learner

    queryset = Learner.objects.filter(is_active=True)
    if class_section is not None:
        # BR-MSG-009. This year's class: promotion keeps last year's enrolment
        # active, so the class alone also matched everyone who had been in it.
        queryset = queryset.filter(
            enrolments__class_section=class_section,
            enrolments__is_active=True,
            enrolments__academic_year__is_current=True,
        )
    return [
        Person(
            kind=RecipientKind.LEARNER,
            pk=learner.pk,
            name=learner.full_name,
            email=learner.email,
            phone=learner.phone,
            user_id=learner.user_id,
        )
        for learner in queryset.distinct()
    ]


def _guardians(class_section=None):
    from apps.learners.models import Guardian

    queryset = Guardian.objects.filter(is_active=True)
    if class_section is not None:
        queryset = queryset.filter(
            learner_links__learner__enrolments__class_section=class_section,
            learner_links__learner__enrolments__is_active=True,
            learner_links__learner__enrolments__academic_year__is_current=True,
            learner_links__learner__is_active=True,
        )
    return [
        Person(
            kind=RecipientKind.GUARDIAN,
            pk=guardian.pk,
            name=guardian.full_name,
            email=guardian.email,
            phone=guardian.phone,
            user_id=guardian.user_id,
        )
        # ★ `.distinct()` is what stops a guardian with three children in the
        # same class being resolved three times.
        for guardian in queryset.distinct()
    ]


_RESOLVERS = {
    AudienceKind.ALL_STAFF: lambda segment: _staff(),
    AudienceKind.STAFF_ROLE: lambda segment: _staff(role=segment.role),
    AudienceKind.ALL_LEARNERS: lambda segment: _learners(),
    AudienceKind.CLASS_LEARNERS: lambda segment: _learners(
        class_section=segment.class_section
    ),
    AudienceKind.ALL_GUARDIANS: lambda segment: _guardians(),
    AudienceKind.CLASS_GUARDIANS: lambda segment: _guardians(
        class_section=segment.class_section
    ),
}


def resolve(segments) -> list[Person]:
    """
    ★ BR-MSG-003. Every person the segments name, once.

    Order is stable — by kind then name — so a preview and the send that follows
    it agree, and so a test can say what it expects.
    """
    people: dict[tuple, Person] = {}
    for segment in segments:
        for person in _RESOLVERS[segment.kind](segment):
            # First mention wins. The addresses come from the person, not the
            # segment, so there is nothing to merge.
            people.setdefault(person.key, person)

    return sorted(people.values(), key=lambda p: (p.kind, p.name.lower(), p.pk))


def summarise(people, *, channels) -> dict:
    """
    What a send would actually do, before it does it.

    ★ Legacy could not answer this. It resolved recipients only while sending,
    so the first time anybody learned how many messages a blast would cost was
    after it had been paid for.
    """
    from apps.messaging.models import Channel

    result = {
        "people": len(people),
        "by_kind": {},
        "by_channel": {},
    }
    for kind in RecipientKind.values:
        count = sum(1 for person in people if person.kind == kind)
        if count:
            result["by_kind"][kind] = count

    for channel in channels:
        if channel == Channel.IN_APP:
            reachable = {p.key for p in people if p.user_id is not None}
            result["by_channel"][channel] = {
                "reachable": len(reachable),
                "no_address": len(people) - len(reachable),
            }
            continue
        addresses = {
            person.address_for(channel) for person in people if person.address_for(channel)
        }
        result["by_channel"][channel] = {
            "reachable": len(addresses),
            "no_address": sum(1 for p in people if not p.address_for(channel)),
        }
    return result
