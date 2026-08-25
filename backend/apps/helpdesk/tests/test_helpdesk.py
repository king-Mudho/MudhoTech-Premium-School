"""
The front desk: enquiries, visitors, calls, post and complaints.

Legacy recorded an intake and stopped. Nothing had a status, an owner as a key,
a due date, or a timestamp.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.helpdesk.models import (
    ActivityNote,
    Complaint,
    Enquiry,
    PhoneCall,
    TicketStatus,
    VisitorLog,
)
from apps.helpdesk.services import frontoffice_service
from apps.helpdesk.services.frontoffice_service import HelpDeskError

pytestmark = pytest.mark.django_db


# ----------------------------------------------------------------- enquiries


def test_an_enquiry_gets_a_reference_and_a_status(enquiry):
    """
    ★ Legacy's `enquiry.status varchar(100)` was free text, so "closed",
    "Closed" and "done" were three different states.
    """
    assert enquiry.reference.startswith("ENQ")
    assert enquiry.status == TicketStatus.OPEN
    assert enquiry.is_open


def test_the_reference_source_is_a_key(enquiry, newspaper):
    """★ Legacy's `enquiry.reference varchar(20)` named the table by string."""
    assert enquiry.reference_source_id == newspaper.pk

    newspaper.name = "Local newspaper"
    newspaper.save(update_fields=["name"])
    enquiry.refresh_from_db()
    assert enquiry.reference_source.name == "Local newspaper"


def test_a_follow_up_date_is_optional(newspaper, db, seeded):
    """
    ★ Legacy's `follow_up_date date NOT NULL` had no default, so an enquiry
    needing no follow-up stored `0000-00-00`.
    """
    enquiry = frontoffice_service.log_enquiry(name="No follow-up needed")
    assert enquiry.follow_up_on is None


def test_a_follow_up_cannot_predate_the_enquiry(db, seeded):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.log_enquiry(
            name="Backwards",
            enquired_on=date(2026, 3, 1),
            follow_up_on=date(2026, 2, 1),
        )
    assert exc.value.code == "follow_up_before_enquiry"


def test_an_enquiry_needs_a_name(db, seeded):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.log_enquiry(name="   ")
    assert exc.value.code == "name_required"


def test_closing_an_enquiry_records_the_outcome(enquiry):
    frontoffice_service.close_enquiry(
        enquiry=enquiry, outcome="Not proceeding — moved away.",
        closed_on=date(2026, 2, 20),
    )
    enquiry.refresh_from_db()

    assert enquiry.status == TicketStatus.CLOSED
    assert enquiry.closed_on == date(2026, 2, 20)
    assert not enquiry.is_open
    assert enquiry.enquired_on == date(2026, 2, 10), "the raise date is untouched"


def test_closing_needs_an_outcome(enquiry):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.close_enquiry(enquiry=enquiry, outcome="  ")
    assert exc.value.code == "outcome_required"


def test_an_enquiry_cannot_close_twice(enquiry):
    frontoffice_service.close_enquiry(enquiry=enquiry, outcome="Done")
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.close_enquiry(enquiry=enquiry, outcome="Again")
    assert exc.value.code == "already_closed"


def test_an_enquiry_can_become_an_admission(enquiry, rudo):
    """★ Legacy had no link from an enquiry to the admission it became."""
    frontoffice_service.close_enquiry(
        enquiry=enquiry, outcome="Admitted.", admitted_learner=rudo
    )
    enquiry.refresh_from_db()
    assert enquiry.admitted_learner_id == rudo.pk


# ---------------------------------------------------------------- complaints


def test_a_complaint_has_a_status(complaint):
    """
    ★ **The defect this register exists to fix.** Legacy's `complaint` had **no
    status column at all**, so nothing could say whether it had been dealt with.
    """
    assert complaint.status == TicketStatus.OPEN
    assert complaint.is_open


def test_a_complaint_type_name_is_not_truncated(complaint, facilities):
    """★ Legacy's `complaint.complaint_type varchar(15)` truncated at 15 chars."""
    assert complaint.complaint_type.name == "Facilities and maintenance"
    assert len(complaint.complaint_type.name) > 15


def test_a_complaint_can_be_overdue(overdue_complaint, complaint):
    """★ Legacy had no due date, so nothing could be late."""
    assert overdue_complaint.is_overdue
    assert not complaint.is_overdue, "its due date has not arrived"


def test_a_resolved_complaint_is_not_overdue(overdue_complaint):
    frontoffice_service.resolve_complaint(
        complaint=overdue_complaint, resolution="Window replaced."
    )
    overdue_complaint.refresh_from_db()
    assert not overdue_complaint.is_overdue


def test_resolving_records_how(complaint):
    resolved_on = complaint.received_on + timedelta(days=1)
    frontoffice_service.resolve_complaint(
        complaint=complaint, resolution="Window replaced.", resolved_on=resolved_on
    )
    complaint.refresh_from_db()

    assert complaint.status == TicketStatus.RESOLVED
    assert complaint.resolved_on == resolved_on
    assert not complaint.is_open


def test_resolving_needs_a_resolution(complaint):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.resolve_complaint(complaint=complaint, resolution="  ")
    assert exc.value.code == "resolution_required"


def test_resolving_before_receiving_is_refused(complaint):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.resolve_complaint(
            complaint=complaint,
            resolution="x",
            resolved_on=complaint.received_on - timedelta(days=1),
        )
    assert exc.value.code == "resolved_before_received"


def test_a_due_date_cannot_precede_receipt(facilities, db, seeded):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.log_complaint(
            name="Backwards",
            complaint_type=facilities,
            description="x",
            received_on=date(2026, 3, 1),
            due_on=date(2026, 2, 1),
        )
    assert exc.value.code == "due_before_received"


# ------------------------------------------------------------ assigning


def test_assigning_gives_it_an_owner(enquiry, officer):
    """★ A real person. Legacy had `assigned varchar(100)`."""
    frontoffice_service.assign(ticket=enquiry, staff=officer)
    enquiry.refresh_from_db()

    assert enquiry.assigned_to_id == officer.pk
    assert enquiry.status == TicketStatus.IN_PROGRESS


def test_assigning_a_complaint(complaint, officer):
    frontoffice_service.assign(ticket=complaint, staff=officer)
    complaint.refresh_from_db()
    assert complaint.assigned_to_id == officer.pk


def test_a_closed_ticket_cannot_be_assigned(enquiry, officer):
    frontoffice_service.close_enquiry(enquiry=enquiry, outcome="Done")
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.assign(ticket=enquiry, staff=officer)
    assert exc.value.code == "already_closed"


# ------------------------------------------------------------------- notes


def test_notes_accumulate(enquiry, officer):
    """
    ★ BR-HLP-002. Legacy overwrote a single description column, so only the most
    recent handling survived.
    """
    frontoffice_service.add_note(
        enquiry=enquiry, note="Telephoned; left a message.",
        noted_on=date(2026, 2, 11), noted_by=officer,
    )
    frontoffice_service.add_note(
        enquiry=enquiry, note="Spoke to Mrs Chikafu; visiting on Friday.",
        noted_on=date(2026, 2, 12),
    )

    notes = ActivityNote.objects.filter(enquiry=enquiry)
    assert notes.count() == 2
    assert notes.first().note.startswith("Telephoned")


def test_a_note_belongs_to_one_thing(enquiry, complaint):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.add_note(
            enquiry=enquiry, complaint=complaint, note="Both?"
        )
    assert exc.value.code == "one_subject"

    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.add_note(note="Neither?")
    assert exc.value.code == "one_subject"


def test_a_note_needs_content(enquiry):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.add_note(enquiry=enquiry, note="   ")
    assert exc.value.code == "note_required"


def test_a_closed_ticket_takes_no_notes(complaint):
    frontoffice_service.resolve_complaint(complaint=complaint, resolution="Done")
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.add_note(complaint=complaint, note="Too late")
    assert exc.value.code == "already_closed"


# ------------------------------------------------------------ ★ the visitors


def test_a_visitor_is_on_site_until_signed_out(visitor):
    """
    ★ **The question a visitor book exists to answer**, and the one legacy could
    not — `in_time` and `out_time` were `varchar(20)`.
    """
    assert visitor.is_on_site
    assert visitor.signed_out_at is None
    assert visitor.minutes_on_site is None

    result = frontoffice_service.on_site()
    assert result["total_visits"] == 1
    assert result["total_people"] == 2
    assert result["rows"][0]["minutes_so_far"] >= 44


def test_signing_out_computes_the_stay(visitor):
    """A real duration — impossible with times as text."""
    frontoffice_service.sign_out(
        visit=visitor, signed_out_at=visitor.signed_in_at + timedelta(minutes=30)
    )
    visitor.refresh_from_db()

    assert not visitor.is_on_site
    assert visitor.minutes_on_site == 30
    assert frontoffice_service.on_site()["total_visits"] == 0


def test_a_visitor_cannot_sign_out_twice(visitor):
    frontoffice_service.sign_out(visit=visitor)
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.sign_out(visit=visitor)
    assert exc.value.code == "already_signed_out"


def test_signing_out_before_signing_in_is_refused(visitor):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.sign_out(
            visit=visitor, signed_out_at=visitor.signed_in_at - timedelta(minutes=5)
        )
    assert exc.value.code == "signed_out_before_in"


def test_a_visitor_needs_a_name(meeting, db, seeded):
    with pytest.raises(HelpDeskError) as exc:
        frontoffice_service.sign_in(name="  ", purpose=meeting)
    assert exc.value.code == "name_required"


def test_on_site_can_be_asked_of_a_past_moment(visitor):
    frontoffice_service.sign_out(
        visit=visitor, signed_out_at=visitor.signed_in_at + timedelta(minutes=30)
    )
    earlier = visitor.signed_in_at + timedelta(minutes=10)
    assert frontoffice_service.on_site(as_of=earlier)["total_visits"] == 1


# ------------------------------------------------------------------- reports


def test_open_tickets_covers_both_registers(enquiry, complaint):
    """
    Legacy kept enquiries and complaints in two tables with no status between
    them, so a handover meant reading both screens and guessing.
    """
    result = frontoffice_service.open_tickets()
    assert result["total"] == 2
    assert {row["kind"] for row in result["rows"]} == {"enquiry", "complaint"}


def test_open_tickets_can_show_only_overdue(overdue_complaint, complaint):
    result = frontoffice_service.open_tickets(overdue_only=True)
    assert result["total"] == 1
    assert result["rows"][0]["reference"] == overdue_complaint.reference


def test_open_tickets_filters_by_owner(enquiry, complaint, officer):
    frontoffice_service.assign(ticket=enquiry, staff=officer)
    result = frontoffice_service.open_tickets(assigned_to=officer)
    assert result["total"] == 1


def test_a_closed_ticket_leaves_the_list(enquiry, complaint):
    frontoffice_service.close_enquiry(enquiry=enquiry, outcome="Done")
    assert frontoffice_service.open_tickets()["total"] == 1


def test_the_enquiry_summary_shows_conversion(enquiry, rudo, newspaper, db, seeded):
    """
    ★ Legacy could not answer this: `source` was free text and nothing linked an
    enquiry to the admission it became.
    """
    frontoffice_service.log_enquiry(name="Walk-in family", source="walk_in")
    frontoffice_service.close_enquiry(
        enquiry=enquiry, outcome="Admitted", admitted_learner=rudo
    )

    result = frontoffice_service.enquiry_summary()
    referral = next(r for r in result["rows"] if r["source"] == "referral")

    assert referral["total"] == 1
    assert referral["admitted"] == 1
    assert referral["conversion_pct"] == 100.0
    assert result["total"] == 2
    assert result["conversion_pct"] == 50.0


def test_the_call_summary_totals_minutes(db, seeded):
    """★ Legacy's `call_dureation varchar(50)` could not be totalled."""
    PhoneCall.objects.create(
        name="Parent", direction="incoming", called_on=date(2026, 2, 10),
        duration_minutes=12,
    )
    PhoneCall.objects.create(
        name="Supplier", direction="incoming", called_on=date(2026, 2, 11),
        duration_minutes=8,
    )
    PhoneCall.objects.create(
        name="Ministry", direction="outgoing", called_on=date(2026, 2, 11),
        duration_minutes=30,
    )

    result = frontoffice_service.call_summary()
    incoming = next(r for r in result["rows"] if r["direction"] == "incoming")

    assert incoming["calls"] == 2
    assert incoming["total_minutes"] == 20
    assert incoming["average_minutes"] == 10.0
    assert result["total_minutes"] == 50


def test_the_postal_register(db, seeded):
    from apps.helpdesk.models import PostalItem

    PostalItem.objects.create(
        direction="dispatch", reference_no="D-001", to_title="Ministry",
        posted_on=date(2026, 2, 10),
    )
    PostalItem.objects.create(
        direction="receive", reference_no="R-001", from_title="Examinations Council",
        posted_on=date(2026, 2, 11),
    )

    assert frontoffice_service.postal_register()["total"] == 2
    assert frontoffice_service.postal_register(direction="dispatch")["total"] == 1
