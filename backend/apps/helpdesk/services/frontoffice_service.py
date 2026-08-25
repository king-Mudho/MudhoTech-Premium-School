"""
The front desk: enquiries, visitors, calls, post and complaints.

Legacy recorded an intake and stopped. Nothing had a status, an owner as a key,
a due date, or a timestamp — and the visitor book stored arrival and departure
as `varchar(20)`, so it could not answer who was still in the building.

BR-HLP-001  An enquiry and a complaint have a state, an owner and a history.
BR-HLP-002  Notes accumulate; they do not overwrite one another.
BR-HLP-003  Closing records how it ended, and the date.
BR-HLP-004  A visitor is signed in and signed out at real times.
BR-HLP-005  A complaint can be due, and can therefore be overdue.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from apps.helpdesk.models import (
    OPEN_STATUSES,
    ActivityNote,
    Complaint,
    Enquiry,
    PhoneCall,
    PostalItem,
    TicketStatus,
    VisitorLog,
)


class HelpDeskError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


# ------------------------------------------------------------------ enquiries


@transaction.atomic
def log_enquiry(
    *,
    name,
    enquired_on=None,
    contact="",
    email="",
    address="",
    source=None,
    reference_source=None,
    class_level=None,
    number_of_children=1,
    description="",
    assigned_to=None,
    follow_up_on=None,
    user=None,
) -> Enquiry:
    """
    Record somebody asking about a place.

    `follow_up_on` is nullable here. Legacy's was `date NOT NULL` with no
    default, so an enquiry needing no follow-up stored `0000-00-00`.
    """
    from apps.schoolsettings.services import numbering_service

    if not name.strip():
        raise HelpDeskError("name_required", "An enquiry needs a name.")

    enquired_on = enquired_on or timezone.localdate()
    if follow_up_on and follow_up_on < enquired_on:
        raise HelpDeskError(
            "follow_up_before_enquiry",
            f"The enquiry was on {enquired_on}; a follow-up cannot predate it.",
        )

    return Enquiry.objects.create(
        reference=numbering_service.allocate("enquiry"),
        name=name.strip(),
        contact=contact,
        email=email,
        address=address,
        source=source or "walk_in",
        reference_source=reference_source,
        class_level=class_level,
        number_of_children=number_of_children,
        enquired_on=enquired_on,
        description=description,
        assigned_to=assigned_to,
        follow_up_on=follow_up_on,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def close_enquiry(
    *, enquiry, outcome, closed_on=None, admitted_learner=None, user=None
) -> Enquiry:
    """
    BR-HLP-003. Say how it ended.

    ★ Legacy's `status varchar(100)` was free text, so "closed", "Closed" and
    "done" were three different states and nothing could count them.
    """
    if not enquiry.is_open:
        raise HelpDeskError(
            "already_closed",
            f"{enquiry.reference} is {enquiry.get_status_display().lower()}.",
        )
    if not outcome.strip():
        raise HelpDeskError("outcome_required", "Say how the enquiry ended.")

    closed_on = closed_on or timezone.localdate()
    if closed_on < enquiry.enquired_on:
        raise HelpDeskError(
            "closed_before_raised",
            f"{enquiry.reference} was raised on {enquiry.enquired_on}.",
        )

    enquiry.status = TicketStatus.CLOSED
    enquiry.outcome = outcome.strip()
    enquiry.closed_on = closed_on
    enquiry.admitted_learner = admitted_learner
    enquiry.updated_by = user
    enquiry.save(
        update_fields=[
            "status", "outcome", "closed_on", "admitted_learner", "updated_by",
            "updated_at",
        ]
    )
    return enquiry


# ----------------------------------------------------------------- complaints


@transaction.atomic
def log_complaint(
    *,
    name,
    complaint_type,
    description,
    received_on=None,
    contact="",
    email="",
    learner=None,
    source=None,
    assigned_to=None,
    due_on=None,
    user=None,
) -> Complaint:
    """
    Record a complaint.

    ★ Legacy's `complaint` had **no status column at all**, so nothing could say
    whether a complaint had been dealt with — and no due date, so nothing could
    be late.
    """
    from apps.schoolsettings.services import numbering_service

    if not name.strip():
        raise HelpDeskError("name_required", "A complaint needs a complainant.")
    if not description.strip():
        raise HelpDeskError("description_required", "A complaint needs a description.")

    received_on = received_on or timezone.localdate()
    if due_on and due_on < received_on:
        raise HelpDeskError(
            "due_before_received",
            f"It was received on {received_on}; it cannot be due earlier.",
        )

    return Complaint.objects.create(
        reference=numbering_service.allocate("complaint"),
        complaint_type=complaint_type,
        source=source or "walk_in",
        name=name.strip(),
        contact=contact,
        email=email,
        learner=learner,
        received_on=received_on,
        description=description.strip(),
        assigned_to=assigned_to,
        due_on=due_on,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def resolve_complaint(
    *, complaint, resolution, resolved_on=None, user=None
) -> Complaint:
    """BR-HLP-003. A resolved complaint says how it was resolved."""
    if not complaint.is_open:
        raise HelpDeskError(
            "already_closed",
            f"{complaint.reference} is {complaint.get_status_display().lower()}.",
        )
    if not resolution.strip():
        raise HelpDeskError(
            "resolution_required", "Say how the complaint was resolved."
        )

    resolved_on = resolved_on or timezone.localdate()
    if resolved_on < complaint.received_on:
        raise HelpDeskError(
            "resolved_before_received",
            f"{complaint.reference} was received on {complaint.received_on}.",
        )

    complaint.status = TicketStatus.RESOLVED
    complaint.resolution = resolution.strip()
    complaint.resolved_on = resolved_on
    complaint.updated_by = user
    complaint.save(
        update_fields=[
            "status", "resolution", "resolved_on", "updated_by", "updated_at"
        ]
    )
    return complaint


@transaction.atomic
def assign(*, ticket, staff, user=None):
    """
    Give an enquiry or a complaint an owner.

    ★ A real person. Legacy had `assigned varchar(100)` on both.
    """
    if not ticket.is_open:
        raise HelpDeskError(
            "already_closed", f"{ticket.reference} is no longer open."
        )

    ticket.assigned_to = staff
    if ticket.status == TicketStatus.OPEN:
        ticket.status = TicketStatus.IN_PROGRESS
    ticket.updated_by = user
    ticket.save(
        update_fields=["assigned_to", "status", "updated_by", "updated_at"]
    )
    return ticket


@transaction.atomic
def add_note(*, note, enquiry=None, complaint=None, noted_on=None, noted_by=None,
             user=None) -> ActivityNote:
    """
    BR-HLP-002. Notes accumulate.

    ★ Legacy overwrote `action_taken` on each edit, so only the most recent
    handling survived.
    """
    if (enquiry is None) == (complaint is None):
        raise HelpDeskError(
            "one_subject", "A note belongs to an enquiry or a complaint."
        )
    if not note.strip():
        raise HelpDeskError("note_required", "Say what happened.")

    ticket = enquiry or complaint
    if not ticket.is_open:
        raise HelpDeskError(
            "already_closed", f"{ticket.reference} is no longer open."
        )

    return ActivityNote.objects.create(
        enquiry=enquiry,
        complaint=complaint,
        noted_on=noted_on or timezone.localdate(),
        note=note.strip(),
        noted_by=noted_by,
        created_by=user,
        updated_by=user,
    )


# ------------------------------------------------------------------- visitors


@transaction.atomic
def sign_in(
    *, name, purpose, signed_in_at=None, contact="", email="", visiting="",
    id_proof="", number_of_people=1, note="", user=None,
) -> VisitorLog:
    """
    ★ BR-HLP-004. A real timestamp, so "who is on site?" is answerable.

    Legacy stored `in_time` and `out_time` as `varchar(20)`.
    """
    if not name.strip():
        raise HelpDeskError("name_required", "A visitor needs a name.")

    return VisitorLog.objects.create(
        name=name.strip(),
        contact=contact,
        email=email,
        purpose=purpose,
        visiting=visiting,
        id_proof=id_proof,
        number_of_people=number_of_people,
        signed_in_at=signed_in_at or timezone.now(),
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def sign_out(*, visit, signed_out_at=None, user=None) -> VisitorLog:
    """Record that they left."""
    if visit.signed_out_at is not None:
        raise HelpDeskError(
            "already_signed_out",
            f"{visit.name} signed out at {visit.signed_out_at}.",
        )

    signed_out_at = signed_out_at or timezone.now()
    if signed_out_at < visit.signed_in_at:
        raise HelpDeskError(
            "signed_out_before_in",
            f"{visit.name} signed in at {visit.signed_in_at}.",
        )

    visit.signed_out_at = signed_out_at
    visit.updated_by = user
    visit.save(update_fields=["signed_out_at", "updated_by", "updated_at"])
    return visit


def on_site(*, as_of=None):
    """
    ★ Who is in the building — the question a visitor book exists to answer, and
    the one legacy could not, because its times were text.
    """
    as_of = as_of or timezone.now()
    visits = (
        VisitorLog.objects.filter(signed_in_at__lte=as_of)
        .filter(Q(signed_out_at__isnull=True) | Q(signed_out_at__gt=as_of))
        .select_related("purpose")
        .order_by("signed_in_at")
    )
    return {
        "as_of": as_of,
        "rows": [
            {
                "visit": visit.pk,
                "name": visit.name,
                "purpose": visit.purpose.name,
                "visiting": visit.visiting,
                "contact": visit.contact,
                "number_of_people": visit.number_of_people,
                "signed_in_at": visit.signed_in_at,
                "minutes_so_far": int(
                    (as_of - visit.signed_in_at).total_seconds() // 60
                ),
            }
            for visit in visits
        ],
        "total_visits": visits.count(),
        "total_people": sum(v.number_of_people for v in visits),
    }


# ------------------------------------------------------------------- reports


def open_tickets(*, assigned_to=None, overdue_only=False):
    """
    Enquiries and complaints still open, in one list.

    Legacy kept them in two tables with no status between them, so a front-desk
    handover meant reading both screens and guessing.
    """
    today = timezone.localdate()

    enquiries = Enquiry.objects.filter(status__in=OPEN_STATUSES).select_related(
        "assigned_to", "class_level"
    )
    complaints = Complaint.objects.filter(status__in=OPEN_STATUSES).select_related(
        "assigned_to", "complaint_type"
    )
    if assigned_to is not None:
        enquiries = enquiries.filter(assigned_to=assigned_to)
        complaints = complaints.filter(assigned_to=assigned_to)

    rows = []
    for enquiry in enquiries:
        overdue = (
            enquiry.follow_up_on is not None and enquiry.follow_up_on < today
        )
        if overdue_only and not overdue:
            continue
        rows.append(
            {
                "kind": "enquiry",
                "id": enquiry.pk,
                "reference": enquiry.reference,
                "name": enquiry.name,
                "subject": (
                    enquiry.class_level.name if enquiry.class_level_id else "Admission"
                ),
                "status": enquiry.status,
                "status_display": enquiry.get_status_display(),
                "assigned_to": (
                    enquiry.assigned_to.full_name if enquiry.assigned_to_id else ""
                ),
                "raised_on": enquiry.enquired_on,
                "due_on": enquiry.follow_up_on,
                "is_overdue": overdue,
                "days_open": (today - enquiry.enquired_on).days,
            }
        )
    for complaint in complaints:
        if overdue_only and not complaint.is_overdue:
            continue
        rows.append(
            {
                "kind": "complaint",
                "id": complaint.pk,
                "reference": complaint.reference,
                "name": complaint.name,
                "subject": complaint.complaint_type.name,
                "status": complaint.status,
                "status_display": complaint.get_status_display(),
                "assigned_to": (
                    complaint.assigned_to.full_name if complaint.assigned_to_id else ""
                ),
                "raised_on": complaint.received_on,
                "due_on": complaint.due_on,
                "is_overdue": complaint.is_overdue,
                "days_open": (today - complaint.received_on).days,
            }
        )

    rows.sort(key=lambda row: (not row["is_overdue"], row["raised_on"]))
    return {
        "as_of": today,
        "rows": rows,
        "total": len(rows),
        "overdue": sum(1 for row in rows if row["is_overdue"]),
    }


def enquiry_summary(*, date_from=None, date_to=None):
    """
    Where enquiries come from, and how many convert.

    ★ Legacy could not answer this: `source` was free text and there was no link
    from an enquiry to the admission it became.
    """
    enquiries = Enquiry.objects.all()
    if date_from:
        enquiries = enquiries.filter(enquired_on__gte=date_from)
    if date_to:
        enquiries = enquiries.filter(enquired_on__lte=date_to)

    rows = []
    for value, label in Enquiry._meta.get_field("source").choices:
        group = enquiries.filter(source=value)
        total = group.count()
        if total == 0:
            continue
        admitted = group.filter(admitted_learner__isnull=False).count()
        rows.append(
            {
                "source": value,
                "source_display": label,
                "total": total,
                "open": group.filter(status__in=OPEN_STATUSES).count(),
                "admitted": admitted,
                "conversion_pct": round(admitted * 100 / total, 1),
            }
        )

    total = enquiries.count()
    admitted = enquiries.filter(admitted_learner__isnull=False).count()
    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": total,
        "admitted": admitted,
        "conversion_pct": round(admitted * 100 / total, 1) if total else 0.0,
    }


def call_summary(*, date_from=None, date_to=None):
    """
    How many calls, and how long on the phone.

    ★ Legacy stored `call_dureation` as a `varchar(50)`, so this could not be
    totalled or averaged.
    """
    calls = PhoneCall.objects.all()
    if date_from:
        calls = calls.filter(called_on__gte=date_from)
    if date_to:
        calls = calls.filter(called_on__lte=date_to)

    rows = []
    for value, label in PhoneCall._meta.get_field("direction").choices:
        group = calls.filter(direction=value)
        aggregate = group.aggregate(
            n=Count("id"), total=Sum("duration_minutes"), mean=Avg("duration_minutes")
        )
        if not aggregate["n"]:
            continue
        rows.append(
            {
                "direction": value,
                "direction_display": label,
                "calls": aggregate["n"],
                "total_minutes": aggregate["total"] or 0,
                "average_minutes": round(aggregate["mean"] or 0, 1),
            }
        )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total_calls": calls.count(),
        "total_minutes": calls.aggregate(t=Sum("duration_minutes"))["t"] or 0,
    }


def postal_register(*, direction=None, date_from=None, date_to=None):
    """Post sent and received."""
    items = PostalItem.objects.all()
    if direction:
        items = items.filter(direction=direction)
    if date_from:
        items = items.filter(posted_on__gte=date_from)
    if date_to:
        items = items.filter(posted_on__lte=date_to)

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": [
            {
                "item": item.pk,
                "reference_no": item.reference_no,
                "direction": item.direction,
                "direction_display": item.get_direction_display(),
                "from_title": item.from_title,
                "to_title": item.to_title,
                "posted_on": item.posted_on,
                "note": item.note,
                "has_attachment": bool(item.attachment),
            }
            for item in items.order_by("-posted_on", "-id")
        ],
        "total": items.count(),
    }
