"""
The public half — anonymous traffic.

★ The two properties that matter: an unpublished page is **never** served, and
the one public write path reaches a moderated queue rather than a staff
register. Legacy failed both.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.website.models import (
    ContactKind,
    ContactMessage,
    ContactStatus,
    Page,
    PublishState,
)
from apps.website.services import contact_service, content_service
from apps.website.services.content_service import WebsiteError

pytestmark = pytest.mark.django_db

BASE = "/api/v1/website/public"


# --------------------------------------------------- ★ drafts stay private


def test_a_published_page_is_served(public_client, published_page):
    response = public_client.get(f"{BASE}/pages/about-us/")

    assert response.status_code == 200
    assert response.json()["title"] == "About us"


def test_a_draft_page_is_a_404(public_client, draft_page):
    """
    ★ BR-WEB-001 — the defect this module exists to fix.

    `Cms_page_model::getBySlug()` never filtered on `publish`, so a draft was
    served to anyone who knew or guessed its slug.
    """
    response = public_client.get(f"{BASE}/pages/fees-2027/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "page_not_found"
    assert "Not announced yet" not in response.content.decode()


def test_a_future_page_is_not_yet_served(public_client, site):
    Page.objects.create(
        title="Next term",
        slug="next-term",
        state=PublishState.PUBLISHED,
        publish_from=timezone.localdate() + timedelta(days=7),
    )

    assert public_client.get(f"{BASE}/pages/next-term/").status_code == 404


def test_an_expired_page_is_no_longer_served(public_client, site):
    Page.objects.create(
        title="Last term",
        slug="last-term",
        state=PublishState.PUBLISHED,
        publish_from=timezone.localdate() - timedelta(days=30),
        publish_until=timezone.localdate() - timedelta(days=1),
    )

    assert public_client.get(f"{BASE}/pages/last-term/").status_code == 404


def test_an_unknown_slug_is_a_404_not_an_error(public_client, site):
    """
    ★ BR-WEB-004. Legacy loaded a '404-page' fallback and then subscripted the
    falsy result on the very next line, so an unknown slug was a fatal error.
    """
    response = public_client.get(f"{BASE}/pages/no-such-page/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "page_not_found"


def test_a_draft_post_is_not_listed(public_client, published_post, draft_post):
    response = public_client.get(f"{BASE}/posts/")

    slugs = {row["slug"] for row in response.json()}
    assert slugs == {"sports-day"}


def test_a_draft_post_is_a_404(public_client, draft_post):
    assert public_client.get(f"{BASE}/posts/staff-outing/").status_code == 404


def test_posts_filter_by_kind(public_client, published_post):
    assert len(public_client.get(f"{BASE}/posts/?kind=news").json()) == 1
    assert len(public_client.get(f"{BASE}/posts/?kind=event").json()) == 0


def test_an_unknown_kind_is_refused(public_client, site):
    response = public_client.get(f"{BASE}/posts/?kind=rumours")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unknown_kind"


def test_the_home_page(public_client, home_page):
    response = public_client.get(f"{BASE}/home/")

    assert response.status_code == 200
    assert response.json()["slug"] == "home"


def test_no_home_page_is_a_404(public_client, site):
    assert public_client.get(f"{BASE}/home/").status_code == 404


# ----------------------------------------------------- ★ the whole site off


def test_nothing_is_served_when_the_site_is_off(public_client, published_page):
    """Legacy honoured `is_active_front_cms` — one of the few flags it read."""
    settings = content_service.settings()
    settings.is_live = False
    settings.save()

    for path in ("/", "/home/", "/menu/", "/posts/", "/pages/about-us/"):
        response = public_client.get(f"{BASE}{path}")
        assert response.status_code == 404, path
        assert response.json()["error"]["code"] == "site_not_live"


# --------------------------------------------------------- ★ the navigation


def test_the_menu_omits_links_to_unpublished_pages(public_client, menu):
    """A menu entry to a draft is a public link to a 404."""
    labels = {row["label"] for row in public_client.get(f"{BASE}/menu/").json()}

    assert labels == {"About", "Ministry"}
    assert "Fees" not in labels


def test_the_menu_carries_urls(public_client, menu):
    rows = {row["label"]: row["url"] for row in public_client.get(f"{BASE}/menu/").json()}

    assert rows["About"] == "/about-us"
    assert rows["Ministry"] == "https://example.test"


# ------------------------------------------------- ★ what the public cannot see


def test_the_public_settings_carry_no_school_data(public_client, site):
    """
    ★ Legacy's `Front_Controller` loaded `getSchoolDetail()` on every anonymous
    request, and that query explicitly selects `bank_details1`, `bank_details2`
    and `bank_details3`.
    """
    body = public_client.get(f"{BASE}/").json()

    for field in body:
        assert "bank" not in field
    assert set(body) == {
        "site_name", "tagline", "logo", "contact_email", "contact_phone",
        "address", "facebook_url", "twitter_url", "instagram_url",
        "youtube_url", "footer_text",
    }


def test_a_public_page_carries_no_internal_fields(public_client, published_page):
    body = public_client.get(f"{BASE}/pages/about-us/").json()

    for field in ("id", "state", "created_by", "updated_by", "publish_until"):
        assert field not in body


def test_the_public_cannot_reach_the_admin_endpoints(public_client, published_page):
    for path in (
        "/api/v1/website/pages/",
        "/api/v1/website/posts/",
        "/api/v1/website/menu-items/",
        "/api/v1/website/contact-messages/",
        "/api/v1/website/settings/",
    ):
        response = public_client.get(path)
        assert response.status_code in (401, 403), path


def test_the_public_cannot_reach_learner_or_financial_data(public_client, site):
    """★ The threat model OQ-3 named."""
    for path in (
        "/api/v1/learners/learners/",
        "/api/v1/billing/invoices/",
        "/api/v1/finance/trial-balance/",
    ):
        response = public_client.get(path)
        assert response.status_code in (401, 403, 404), path


# ------------------------------------------------------- ★ the contact form


def test_submitting_a_message(public_client, site):
    response = public_client.post(
        f"{BASE}/contact/",
        {
            "name": "Farai Chikafu",
            "email": "farai@home.test",
            "message": "Do you have space in Grade 4?",
        },
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["accepted"] is True

    contact = ContactMessage.objects.get()
    assert contact.status == ContactStatus.NEW
    assert contact.enquiry is None


def test_a_submission_creates_no_front_office_record(public_client, site):
    """
    ★ BR-WEB-003 — the defect this exists to fix.

    `Welcome::page()` called `Visitors_model->add()` and `complaint_Model->add()`
    directly from an anonymous POST, writing into the school's internal
    registers.
    """
    from apps.helpdesk.models import Complaint, Enquiry, VisitorLog

    public_client.post(
        f"{BASE}/contact/",
        {
            "kind": "complaint",
            "name": "Somebody",
            "email": "someone@example.test",
            "message": "The bus was late.",
        },
        format="json",
    )

    assert ContactMessage.objects.count() == 1
    assert Enquiry.objects.count() == 0
    assert Complaint.objects.count() == 0
    assert VisitorLog.objects.count() == 0


def test_the_response_reveals_nothing_about_the_record(public_client, site):
    """A public caller learns it was accepted, not what it became."""
    body = public_client.post(
        f"{BASE}/contact/",
        {"name": "A", "email": "a@example.test", "message": "Hello"},
        format="json",
    ).json()

    assert set(body) == {"accepted", "message"}
    assert "id" not in body


def test_a_message_needs_a_way_to_reply(public_client, site):
    response = public_client.post(
        f"{BASE}/contact/",
        {"name": "Anonymous", "message": "No way to reach me"},
        format="json",
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "contact_required"


def test_a_blank_name_is_refused_by_the_serializer(public_client, site):
    """DRF strips whitespace, so this never reaches the service."""
    response = public_client.post(
        f"{BASE}/contact/",
        {"name": "   ", "email": "a@example.test", "message": "Hello"},
        format="json",
    )

    assert response.status_code == 400
    assert "name" in response.json()["error"]["details"]


def test_the_service_refuses_a_blank_name_too(db, seeded, site):
    """The rule holds at the service, whatever the caller went through."""
    with pytest.raises(WebsiteError) as exc:
        contact_service.submit(name="   ", email="a@example.test", message="Hello")
    assert exc.value.code == "name_required"


def test_the_service_refuses_a_blank_message(db, seeded, site):
    with pytest.raises(WebsiteError) as exc:
        contact_service.submit(name="A", email="a@example.test", message="   ")
    assert exc.value.code == "message_required"


def test_the_form_is_rate_limited(public_client, site):
    """
    ★ Legacy had no limit of any kind on a form that wrote to staff tables — a
    script could fill both registers in a minute.
    """
    site.contact_rate_limit_per_hour = 2
    site.save()

    for _ in range(2):
        response = public_client.post(
            f"{BASE}/contact/",
            {"name": "Flood", "email": "f@example.test", "message": "x"},
            format="json",
        )
        assert response.status_code == 201

    response = public_client.post(
        f"{BASE}/contact/",
        {"name": "Flood", "email": "f@example.test", "message": "x"},
        format="json",
    )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    assert ContactMessage.objects.count() == 2


def test_the_form_is_closed_when_the_site_is_off(public_client, site):
    site.is_live = False
    site.save()

    response = public_client.post(
        f"{BASE}/contact/",
        {"name": "A", "email": "a@example.test", "message": "Hello"},
        format="json",
    )

    assert response.status_code == 404
    assert ContactMessage.objects.count() == 0


def test_a_forwarded_header_is_not_trusted_by_default(db, seeded, rf, settings):
    settings.USE_X_FORWARDED_FOR = False
    request = rf.post("/", HTTP_X_FORWARDED_FOR="1.2.3.4", REMOTE_ADDR="10.0.0.1")

    assert contact_service.client_ip(request) == "10.0.0.1"
