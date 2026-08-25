"""
Functional parity — Help Desk / Front Office.

The defining defect is narrow and specific: Front Office is the best-guarded
area of the legacy codebase, and its file downloads have no permission check at
all. The second is structural: five intake registers with no status, no owner
and no timestamps between them.
"""

from datetime import date, timedelta

import pytest
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.helpdesk.models import (
    ActivityNote,
    Complaint,
    ComplaintType,
    Enquiry,
    PhoneCall,
    PostalItem,
    TicketStatus,
    VisitorLog,
)
from apps.helpdesk.services import frontoffice_service
from apps.helpdesk.services.frontoffice_service import HelpDeskError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------ ★ the attachments


def test_parity_attachments_are_not_fetched_by_filename(teacher_client, admin_client):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    Three controllers carry the same method, none of them checked:

        public function download($documents) {
            $filepath = "./uploads/front_office/dispatch_receive/" . $documents;
            $data = file_get_contents($filepath);
            force_download($documents, $data);
        }

    No permission check, and the filename is concatenated into a path with no
    sanitisation. `Dispatch::imagedelete($id, $image)` is unguarded too.

    `permitted_uri_chars` blocks a literal `/` in a URI segment, so the simplest
    traversal is stopped; whether an encoded separator survives is
    server-dependent and untested. **The missing authorisation is unambiguous
    either way.**

    Here an attachment is a `FileField` on a permissioned resource: there is no
    endpoint that takes a filename at all.
    """
    from django.urls import NoReverseMatch

    with pytest.raises(NoReverseMatch):
        reverse("v1:helpdesk:postal-download", args=["anything.pdf"])

    # And the resource that owns attachments is gated.
    assert teacher_client.get(reverse("v1:helpdesk:postal-list")).status_code == 403
    assert admin_client.get(reverse("v1:helpdesk:postal-list")).status_code == 200


def test_parity_deleting_an_attachment_is_gated(teacher_client, db, seeded):
    """
    ★ **Deprecate** MKS. `Dispatch::imagedelete($id, $image)` deletes an
    attachment with no permission check.
    """
    item = PostalItem.objects.create(
        direction="dispatch", reference_no="D-001", posted_on=date(2026, 2, 10)
    )
    assert teacher_client.delete(
        reverse("v1:helpdesk:postal-detail", args=[item.pk])
    ).status_code == 403
    assert PostalItem.objects.filter(pk=item.pk).exists()


# ------------------------------------------------------ ★ state and owner


def test_parity_a_complaint_has_a_status(complaint):
    """
    ★ **Improve** MKS. `complaint` had **no status column at all**, so nothing
    could say whether a complaint had been dealt with — only a single
    `action_taken varchar(200)` that each edit overwrote.
    """
    field_names = {f.name for f in Complaint._meta.get_fields()}
    assert "status" in field_names
    assert "resolved_on" in field_names
    assert "due_on" in field_names

    assert complaint.status == TicketStatus.OPEN
    frontoffice_service.resolve_complaint(
        complaint=complaint, resolution="Window replaced."
    )
    complaint.refresh_from_db()
    assert complaint.status == TicketStatus.RESOLVED


def test_parity_the_status_is_a_choice_not_free_text():
    """
    ★ **Deprecate** MKS. `enquiry.status varchar(100)` was free text, so
    "closed", "Closed" and "done" were three different states and nothing could
    count them.
    """
    field = Enquiry._meta.get_field("status")
    assert field.choices
    assert {c[0] for c in field.choices} == {
        "open",
        "in_progress",
        "resolved",
        "closed",
    }


def test_parity_the_owner_is_a_person(enquiry, officer):
    """
    ★ **Deprecate** MKS. `enquiry.assigned varchar(100)` and
    `complaint.assigned varchar(50)` — the staff member as a name string.
    """
    frontoffice_service.assign(ticket=enquiry, staff=officer)
    enquiry.refresh_from_db()
    assert enquiry.assigned_to_id == officer.pk

    officer.user.last_name = "Moyo-Dube"
    officer.user.save(update_fields=["last_name"])
    enquiry.refresh_from_db()
    assert enquiry.assigned_to.full_name == "Nyasha Moyo-Dube"


def test_parity_notes_are_not_overwritten(complaint, officer):
    """
    ★ **Improve** MKS. A single `action_taken varchar(200)` that each edit
    overwrote — the same defect shape as Discipline's incident record.
    """
    frontoffice_service.add_note(
        complaint=complaint, note="Reported to the caretaker.", noted_by=officer
    )
    frontoffice_service.add_note(complaint=complaint, note="Glazier booked.")

    assert ActivityNote.objects.filter(complaint=complaint).count() == 2


# ------------------------------------------------------ ★ the visitor book


def test_parity_visitor_times_are_timestamps(visitor):
    """
    ★ **Deprecate** MKS. `visitors_book.in_time varchar(20)` and
    `.out_time varchar(20)` — times as **text**, so nothing could compute how
    long a visitor stayed, sort by arrival, or answer "who is still in the
    building?"
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = 'helpdesk_visitorlog'
            AND column_name IN ('signed_in_at', 'signed_out_at')
            """
        )
        rows = dict(cursor.fetchall())

    assert rows["signed_in_at"] == "timestamp with time zone"
    assert rows["signed_out_at"] == "timestamp with time zone"

    frontoffice_service.sign_out(
        visit=visitor, signed_out_at=visitor.signed_in_at + timedelta(minutes=30)
    )
    visitor.refresh_from_db()
    assert visitor.minutes_on_site == 30


def test_parity_who_is_on_site_is_answerable(visitor):
    """The one question a visitor book exists for."""
    result = frontoffice_service.on_site()
    assert result["total_visits"] == 1
    assert result["rows"][0]["name"] == "Mr Banda"


def test_parity_the_people_count_is_spelled_correctly():
    """**Deprecate** MKS. `visitors_book.no_of_pepple`."""
    field_names = {f.name for f in VisitorLog._meta.get_fields()}
    assert "number_of_people" in field_names
    assert "no_of_pepple" not in field_names


# ------------------------------------------------------------------- schema


def test_parity_the_call_duration_is_a_number():
    """
    ★ **Deprecate** MKS. `general_calls.call_dureation varchar(50)` —
    misspelled, *and* a duration stored as text, so call time could not be
    totalled or averaged.
    """
    field_names = {f.name for f in PhoneCall._meta.get_fields()}
    assert "duration_minutes" in field_names
    assert "call_dureation" not in field_names

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT data_type FROM information_schema.columns
            WHERE table_name = 'helpdesk_phonecall'
            AND column_name = 'duration_minutes'
            """
        )
        assert cursor.fetchone()[0] in ("integer", "smallint")


def test_parity_the_postal_date_is_a_date():
    """
    **Deprecate** MKS. `dispatch_receive.date varchar(20)` — the dispatch date
    as text, sitting beside a real `created_at timestamp`; `updated_at
    varchar(255)`.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = 'helpdesk_postalitem'
            AND column_name IN ('posted_on', 'created_at', 'updated_at')
            """
        )
        rows = dict(cursor.fetchall())

    assert rows["posted_on"] == "date"
    assert rows["created_at"] == "timestamp with time zone"
    assert rows["updated_at"] == "timestamp with time zone"


def test_parity_a_complaint_type_name_is_not_fifteen_characters(facilities):
    """
    ★ **Deprecate** MKS. `complaint.complaint_type varchar(15)` held the type as
    a **string**, fifteen characters wide, although `complaint_type` was a
    table. Anything longer truncated on the way in.
    """
    assert len(facilities.name) > 15

    field = ComplaintType._meta.get_field("name")
    assert field.max_length >= 100


def test_parity_the_lookups_are_keys(enquiry, newspaper, visitor, meeting):
    """
    **Deprecate** MKS. `enquiry.reference varchar(20)` and
    `visitors_book.purpose varchar(20)` named their tables by string.
    """
    assert enquiry.reference_source_id == newspaper.pk
    assert visitor.purpose_id == meeting.pk

    meeting.name = "Scheduled meeting"
    meeting.save(update_fields=["name"])
    visitor.refresh_from_db()
    assert visitor.purpose.name == "Scheduled meeting"


def test_parity_the_class_is_a_key_not_a_bare_int(enquiry, grade4):
    """**Deprecate** MKS. `enquiry.class int(11)` with no foreign key."""
    assert enquiry.class_level_id == grade4.pk

    field = Enquiry._meta.get_field("class_level")
    assert field.is_relation


def test_parity_there_are_timestamps():
    """
    ★ **Deprecate** MKS. `enquiry`, `visitors_book`, `general_calls` and
    `complaint` have **no `created_at` or `updated_at` at all**.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'helpdesk_%'
            AND column_name IN ('created_at', 'updated_at')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        assert data_type == "timestamp with time zone", f"{table}.{column}"


def test_parity_a_follow_up_date_may_be_absent(db, seeded):
    """
    **Deprecate** MKS. `enquiry.follow_up_date date NOT NULL` and
    `general_calls.follow_up_date date NOT NULL` had no default, so a record
    needing no follow-up stored `0000-00-00`.
    """
    enquiry = frontoffice_service.log_enquiry(name="No follow-up")
    assert enquiry.follow_up_on is None

    assert Enquiry._meta.get_field("follow_up_on").null
    assert PhoneCall._meta.get_field("follow_up_on").null


def test_parity_a_contact_number_fits(db, seeded, meeting):
    """
    **Deprecate** MKS. `visitors_book.contact varchar(12)` and
    `general_calls.contact varchar(12)` — an international number with a country
    code and spaces does not fit in twelve characters.
    """
    number = "+263 77 123 4567"
    assert len(number) > 12

    visit = frontoffice_service.sign_in(
        name="Long number", purpose=meeting, contact=number
    )
    visit.refresh_from_db()
    assert visit.contact == number


def test_parity_an_enquiry_is_never_hard_deleted(enquiry):
    """An enquiry is a record of contact with a family."""
    enquiry.delete()

    assert not Enquiry.objects.filter(pk=enquiry.pk).exists()
    assert Enquiry.all_objects.filter(pk=enquiry.pk).exists()
