"""API tests — routes, permissions, the five registers, exports."""

from datetime import date, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.helpdesk.models import Complaint, Enquiry, VisitorLog
from apps.helpdesk.services import frontoffice_service

pytestmark = pytest.mark.django_db


# ----------------------------------------------------------------- enquiries


def test_log_an_enquiry(admin_client, newspaper, grade4):
    follow_up_on = timezone.localdate() + timedelta(days=30)
    r = admin_client.post(
        reverse("v1:helpdesk:enquiry-list"),
        {
            "name": "Mrs Chikafu",
            "contact": "+263 77 123 4567",
            "source": "referral",
            "reference_source": newspaper.pk,
            "class_level": grade4.pk,
            "number_of_children": 2,
            "follow_up_on": follow_up_on.isoformat(),
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["reference"].startswith("ENQ")
    assert r.data["status"] == "open"
    assert r.data["follow_up_on"] == follow_up_on.isoformat()
    assert r.data["is_open"] is True
    assert r.data["reference_source_name"] == "Newspaper advertisement"


def test_an_enquiry_needs_no_follow_up_date(admin_client):
    """★ Legacy's `follow_up_date date NOT NULL` had no default."""
    r = admin_client.post(
        reverse("v1:helpdesk:enquiry-list"), {"name": "Walk-in"}, format="json"
    )
    assert r.status_code == 201
    assert r.data["follow_up_on"] is None


def test_assign_an_enquiry(admin_client, enquiry, officer):
    r = admin_client.post(
        reverse("v1:helpdesk:enquiry-assign", args=[enquiry.pk]),
        {"staff": officer.pk},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["assigned_to_name"] == "Nyasha Moyo"
    assert r.data["status"] == "in_progress"


def test_add_a_note_to_an_enquiry(admin_client, enquiry, officer):
    """★ Notes accumulate — legacy overwrote one column."""
    for text in ("Telephoned.", "Spoke to the parent."):
        r = admin_client.post(
            reverse("v1:helpdesk:enquiry-add-note", args=[enquiry.pk]),
            {"note": text, "noted_by": officer.pk},
            format="json",
        )
        assert r.status_code == 201, r.data

    r = admin_client.get(reverse("v1:helpdesk:enquiry-detail", args=[enquiry.pk]))
    assert len(r.data["notes"]) == 2


def test_close_an_enquiry(admin_client, enquiry, rudo):
    r = admin_client.post(
        reverse("v1:helpdesk:enquiry-close", args=[enquiry.pk]),
        {"outcome": "Admitted.", "admitted_learner": rudo.pk},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["status"] == "closed"
    assert r.data["is_open"] is False
    assert r.data["admitted_learner"] == rudo.pk


def test_closing_without_an_outcome_is_a_400(admin_client, enquiry):
    r = admin_client.post(
        reverse("v1:helpdesk:enquiry-close", args=[enquiry.pk]), {}, format="json"
    )
    assert r.status_code == 400


def test_enquiries_filter_to_open(admin_client, enquiry):
    r = admin_client.get(reverse("v1:helpdesk:enquiry-list"), {"open": "true"})
    assert r.data["count"] == 1

    frontoffice_service.close_enquiry(enquiry=enquiry, outcome="Done")
    r = admin_client.get(reverse("v1:helpdesk:enquiry-list"), {"open": "true"})
    assert r.data["count"] == 0


# ---------------------------------------------------------------- complaints


def test_log_a_complaint(admin_client, facilities):
    r = admin_client.post(
        reverse("v1:helpdesk:complaint-list"),
        {
            "name": "Mr Ncube",
            "complaint_type": facilities.pk,
            "description": "The classroom window is broken.",
            # Received today, so the due date must not be in the past (it was a
            # fixed date once, and the test broke when that date went by).
            "due_on": (timezone.localdate() + timedelta(days=7)).isoformat(),
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["reference"].startswith("CMP")
    assert r.data["status"] == "open", "legacy had no status column at all"
    assert r.data["complaint_type_name"] == "Facilities and maintenance"


def test_resolve_a_complaint(admin_client, complaint):
    r = admin_client.post(
        reverse("v1:helpdesk:complaint-resolve", args=[complaint.pk]),
        {"resolution": "Window replaced."},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["status"] == "resolved"
    assert r.data["resolved_on"] is not None
    assert r.data["is_open"] is False


def test_resolving_twice_is_a_conflict(admin_client, complaint):
    frontoffice_service.resolve_complaint(complaint=complaint, resolution="Done")
    r = admin_client.post(
        reverse("v1:helpdesk:complaint-resolve", args=[complaint.pk]),
        {"resolution": "Again"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "already_closed"


def test_an_overdue_complaint_says_so(admin_client, overdue_complaint):
    """★ Legacy had no due date, so nothing could be late."""
    r = admin_client.get(
        reverse("v1:helpdesk:complaint-detail", args=[overdue_complaint.pk])
    )
    assert r.data["is_overdue"] is True


# ------------------------------------------------------------ ★ visitors


def test_sign_a_visitor_in_and_out(admin_client, meeting):
    r = admin_client.post(
        reverse("v1:helpdesk:visitor-list"),
        {
            "name": "Mr Banda",
            "purpose": meeting.pk,
            "visiting": "The head teacher",
            "number_of_people": 2,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["is_on_site"] is True
    assert r.data["minutes_on_site"] is None
    visit_id = r.data["id"]

    r = admin_client.post(
        reverse("v1:helpdesk:visitor-sign-out", args=[visit_id]), {}, format="json"
    )
    assert r.status_code == 200
    assert r.data["is_on_site"] is False
    assert r.data["minutes_on_site"] is not None


def test_signing_out_twice_is_a_conflict(admin_client, visitor):
    frontoffice_service.sign_out(visit=visitor)
    r = admin_client.post(
        reverse("v1:helpdesk:visitor-sign-out", args=[visitor.pk]), {}, format="json"
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "already_signed_out"


def test_who_is_on_site(admin_client, visitor):
    """
    ★ The question a visitor book exists to answer, and the one legacy could not
    — `in_time` and `out_time` were `varchar(20)`.
    """
    r = admin_client.get(reverse("v1:helpdesk:on-site"))
    assert r.status_code == 200
    assert r.data["total_visits"] == 1
    assert r.data["total_people"] == 2
    assert r.data["rows"][0]["minutes_so_far"] >= 44


def test_on_site_exports(admin_client, visitor):
    r = admin_client.get(reverse("v1:helpdesk:on-site"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    assert "Mr Banda" in r.content.decode()


def test_visitors_filter_to_on_site(admin_client, visitor):
    r = admin_client.get(reverse("v1:helpdesk:visitor-list"), {"on_site": "true"})
    assert r.data["count"] == 1

    frontoffice_service.sign_out(visit=visitor)
    r = admin_client.get(reverse("v1:helpdesk:visitor-list"), {"on_site": "true"})
    assert r.data["count"] == 0


# -------------------------------------------------------------- calls, post


def test_log_a_call(admin_client):
    r = admin_client.post(
        reverse("v1:helpdesk:call-list"),
        {
            "name": "A parent",
            "direction": "incoming",
            "called_on": "2026-02-10",
            "duration_minutes": 12,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["duration_minutes"] == 12, "a real number, not `call_dureation`"


def test_log_a_postal_item(admin_client):
    r = admin_client.post(
        reverse("v1:helpdesk:postal-list"),
        {
            "reference_no": "D-001",
            "direction": "dispatch",
            "to_title": "Ministry of Education",
            "posted_on": "2026-02-10",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["posted_on"] == "2026-02-10", "a real date, not varchar(20)"


def test_the_postal_register(admin_client):
    from apps.helpdesk.models import PostalItem

    PostalItem.objects.create(
        direction="dispatch", reference_no="D-001", posted_on=date(2026, 2, 10)
    )
    PostalItem.objects.create(
        direction="receive", reference_no="R-001", posted_on=date(2026, 2, 11)
    )

    r = admin_client.get(reverse("v1:helpdesk:postal-register"))
    assert r.data["total"] == 2

    r = admin_client.get(
        reverse("v1:helpdesk:postal-register"), {"direction": "dispatch"}
    )
    assert r.data["total"] == 1


# ------------------------------------------------------------------ reports


def test_open_tickets_covers_both_registers(admin_client, enquiry, complaint):
    r = admin_client.get(reverse("v1:helpdesk:open-tickets"))
    assert r.status_code == 200
    assert r.data["total"] == 2
    assert {row["kind"] for row in r.data["rows"]} == {"enquiry", "complaint"}


def test_open_tickets_exports(admin_client, enquiry):
    r = admin_client.get(reverse("v1:helpdesk:open-tickets"), {"export": "csv"})
    assert r.status_code == 200
    assert enquiry.reference in r.content.decode()


def test_overdue_only(admin_client, overdue_complaint, complaint):
    r = admin_client.get(
        reverse("v1:helpdesk:open-tickets"), {"overdue": "true"}
    )
    assert r.data["total"] == 1
    assert r.data["overdue"] == 1


def test_the_enquiry_summary(admin_client, enquiry, rudo):
    frontoffice_service.close_enquiry(
        enquiry=enquiry, outcome="Admitted", admitted_learner=rudo
    )
    r = admin_client.get(reverse("v1:helpdesk:enquiry-summary"))
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["conversion_pct"] == 100.0


def test_the_enquiry_summary_exports(admin_client, enquiry):
    r = admin_client.get(reverse("v1:helpdesk:enquiry-summary"), {"export": "csv"})
    assert r.status_code == 200
    assert "TOTAL" in r.content.decode()


def test_the_call_summary(admin_client):
    from apps.helpdesk.models import PhoneCall

    PhoneCall.objects.create(
        name="A", direction="incoming", called_on=date(2026, 2, 10),
        duration_minutes=10,
    )
    PhoneCall.objects.create(
        name="B", direction="incoming", called_on=date(2026, 2, 11),
        duration_minutes=20,
    )

    r = admin_client.get(reverse("v1:helpdesk:call-summary"))
    assert r.status_code == 200
    assert r.data["total_minutes"] == 30
    assert r.data["rows"][0]["average_minutes"] == 15.0


def test_a_bad_date_is_a_400(admin_client):
    r = admin_client.get(
        reverse("v1:helpdesk:enquiry-summary"), {"date_from": "not-a-date"}
    )
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------------- permissions


def test_the_cashier_runs_the_front_desk(cashier_client, meeting, facilities):
    """The Cashier holds `helpdesk.*` RW — the front desk is their job."""
    assert cashier_client.get(reverse("v1:helpdesk:enquiry-list")).status_code == 200
    r = cashier_client.post(
        reverse("v1:helpdesk:visitor-list"),
        {"name": "A visitor", "purpose": meeting.pk},
        format="json",
    )
    assert r.status_code == 201


def test_a_teacher_is_locked_out(teacher_client):
    """`HasModulePermission` fails closed — no helpdesk grant, no access."""
    assert teacher_client.get(reverse("v1:helpdesk:enquiry-list")).status_code == 403
    assert teacher_client.get(reverse("v1:helpdesk:complaint-list")).status_code == 403
    assert teacher_client.get(reverse("v1:helpdesk:on-site")).status_code == 403


def test_the_setup_registers_are_separately_gated(cashier_client):
    """
    ★ MKS gates these on `setup_font_office` — "font", not "front". It is
    misspelled identically in the database, so its checks do work.
    """
    r = cashier_client.get(reverse("v1:helpdesk:complaint-type-list"))
    assert r.status_code == 200


def test_anonymous_is_rejected():
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:helpdesk:enquiry-list")).status_code in (401, 403)
    assert client.get(reverse("v1:helpdesk:on-site")).status_code in (401, 403)
