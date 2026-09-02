"""
The staff half — managing the site, and moderating what the public sent.

★ Legacy's CMS admin is the **best-wired permission area in the codebase**: all
seven codes exist in `permission_category` and every controller uses its own.
The gaps are specific: `Menus::updateMenu()` — the method that saves the public
navigation — is gated on `can_view`; `additem()`, `deleteMenuItem()` and
`delete_image()` have no check; and `Events::ajaxupload()` is an unguarded
multi-file upload attaching images to a `program_id` taken straight from POST.
"""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.website.models import (
    ContactMessage,
    ContactStatus,
    MenuItem,
    Page,
    PublishState,
)
from apps.website.services import contact_service, content_service
from apps.website.services.content_service import WebsiteError

pytestmark = pytest.mark.django_db

BASE = "/api/v1/website"
PUBLIC = "/api/v1/website/public"


# ------------------------------------------------------------- ★ publishing


def test_publishing_makes_a_page_public(admin_client, public_client, draft_page):
    """★ And this actually works, because the public reader consults the state."""
    assert public_client.get(f"{PUBLIC}/pages/fees-2027/").status_code == 404

    response = admin_client.post(f"{BASE}/pages/{draft_page.pk}/publish/")

    assert response.status_code == 200
    assert response.json()["is_live"] is True
    assert public_client.get(f"{PUBLIC}/pages/fees-2027/").status_code == 200


def test_unpublishing_takes_it_down(admin_client, public_client, published_page):
    admin_client.post(f"{BASE}/pages/{published_page.pk}/unpublish/")

    assert public_client.get(f"{PUBLIC}/pages/about-us/").status_code == 404
    assert Page.objects.filter(pk=published_page.pk).exists()


def test_publishing_twice_is_refused(admin_client, published_page):
    response = admin_client.post(f"{BASE}/pages/{published_page.pk}/publish/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_published"


def test_unpublishing_a_draft_is_refused(admin_client, draft_page):
    response = admin_client.post(f"{BASE}/pages/{draft_page.pk}/unpublish/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_draft"


def test_publishing_into_a_closed_window_is_refused(admin_client, site):
    from datetime import timedelta

    page = Page.objects.create(
        title="Old news",
        slug="old-news",
        publish_from=timezone.localdate() - timedelta(days=30),
        publish_until=timezone.localdate() - timedelta(days=1),
    )

    response = admin_client.post(f"{BASE}/pages/{page.pk}/publish/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "window_has_passed"


def test_the_state_cannot_be_set_by_a_patch(admin_client, draft_page):
    """Publishing is an act, not a field edit."""
    response = admin_client.patch(
        f"{BASE}/pages/{draft_page.pk}/",
        {"state": "published"},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["state"] == "draft"


# ------------------------------------------------------------ ★ the home page


def test_only_one_page_can_be_the_home_page(admin_client, home_page, published_page):
    """★ Legacy's `is_homepage int(1)` let any number of pages claim it."""
    admin_client.post(f"{BASE}/pages/{published_page.pk}/set-home/")

    home_page.refresh_from_db()
    published_page.refresh_from_db()
    assert published_page.is_home is True
    assert home_page.is_home is False
    assert Page.objects.filter(is_home=True).count() == 1


def test_the_database_refuses_two_home_pages(home_page, site):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Page.objects.create(title="Other", slug="other", is_home=True)


# ------------------------------------------------------------------ ★ slugs


def test_a_slug_is_unique(published_page, site):
    """★ Legacy's `slug varchar(200) DEFAULT NULL` had no constraint."""
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Page.objects.create(title="Copy", slug="about-us")


# ---------------------------------------------------------- ★ the navigation


def test_a_menu_item_must_point_somewhere(site):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MenuItem.objects.create(label="Nowhere")


def test_a_menu_item_cannot_point_two_ways(site, published_page):
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MenuItem.objects.create(
                label="Both", page=published_page, external_url="https://x.test"
            )


def test_saving_the_navigation_needs_more_than_view(teacher_client, published_page):
    """
    ★ `Menus::updateMenu()` — the method that saved the public navigation — was
    gated on `can_view`, the weakest flag there is.
    """
    response = teacher_client.post(
        f"{BASE}/menu-items/",
        {"label": "Injected", "page": published_page.pk},
        format="json",
    )
    assert response.status_code == 403


def test_an_administrator_can_manage_the_navigation(admin_client, published_page):
    response = admin_client.post(
        f"{BASE}/menu-items/",
        {"label": "About", "page": published_page.pk, "sequence": 1},
        format="json",
    )
    assert response.status_code == 201


# -------------------------------------------------------------- ★ moderation


def test_the_queue_lists_submissions(admin_client, contact):
    response = admin_client.get(f"{BASE}/contact-messages/")

    assert response.status_code == 200
    assert response.json()["results"][0]["name"] == "Farai Chikafu"
    assert response.json()["results"][0]["status"] == "new"


def test_accepting_creates_the_enquiry(admin_client, admin_user, contact):
    """
    ★ The only path from the public site into a staff register, and it is a
    named person's act.
    """
    from apps.helpdesk.models import Enquiry

    response = admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    assert response.status_code == 200, response.json()
    contact.refresh_from_db()
    assert contact.status == ContactStatus.ACCEPTED
    assert contact.handled_by == admin_user
    assert contact.enquiry is not None

    enquiry = Enquiry.objects.get()
    assert enquiry.name == "Farai Chikafu"
    assert enquiry.source == "website"


def test_accepting_a_complaint_creates_the_complaint(
    admin_client, site, complaint_type
):
    from apps.helpdesk.models import Complaint
    from apps.website.models import ContactKind

    contact = ContactMessage.objects.create(
        kind=ContactKind.COMPLAINT,
        name="Somebody",
        email="s@example.test",
        message="The bus was late.",
    )

    response = admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    assert response.status_code == 200, response.json()
    assert Complaint.objects.count() == 1
    contact.refresh_from_db()
    assert contact.complaint is not None


def test_accepting_a_complaint_needs_a_type(admin_client, site):
    from apps.website.models import ContactKind

    contact = ContactMessage.objects.create(
        kind=ContactKind.COMPLAINT, name="A", email="a@example.test", message="x"
    )

    response = admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_complaint_type"


def test_accepting_twice_is_refused(admin_client, contact):
    admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    response = admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_handled"


def test_marking_spam_creates_nothing(admin_client, contact):
    from apps.helpdesk.models import Enquiry

    response = admin_client.post(f"{BASE}/contact-messages/{contact.pk}/spam/")

    assert response.status_code == 200
    contact.refresh_from_db()
    assert contact.status == ContactStatus.SPAM
    assert Enquiry.objects.count() == 0


def test_an_accepted_message_cannot_be_marked_spam(admin_client, contact):
    admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    response = admin_client.post(f"{BASE}/contact-messages/{contact.pk}/spam/")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_accepted"


def test_a_message_cannot_be_created_through_the_admin_api(admin_client, site):
    """Submissions come from the public form, never from staff."""
    assert (
        admin_client.post(f"{BASE}/contact-messages/", {}, format="json").status_code
        == 405
    )


# ------------------------------------------------------------ ★ permissions


def test_a_teacher_cannot_manage_the_website(teacher_client, published_page, contact):
    """`HasModulePermission` fails closed."""
    for path in ("pages", "posts", "menu-items", "contact-messages"):
        assert teacher_client.get(f"{BASE}/{path}/").status_code == 403
    assert teacher_client.get(f"{BASE}/settings/").status_code == 403


def test_a_teacher_cannot_publish(teacher_client, draft_page):
    assert (
        teacher_client.post(f"{BASE}/pages/{draft_page.pk}/publish/").status_code
        == 403
    )


def test_a_teacher_cannot_accept_a_message(teacher_client, contact):
    assert (
        teacher_client.post(
            f"{BASE}/contact-messages/{contact.pk}/accept/"
        ).status_code
        == 403
    )


# --------------------------------------------------------------- ★ settings


def test_reading_the_settings(admin_client, site):
    response = admin_client.get(f"{BASE}/settings/")

    assert response.status_code == 200
    assert response.json()["site_name"] == "Chikafu Primary"


def test_switching_the_site_off(admin_client, public_client, published_page):
    admin_client.patch(f"{BASE}/settings/", {"is_live": False}, format="json")

    assert public_client.get(f"{PUBLIC}/pages/about-us/").status_code == 404


def test_the_settings_carry_no_credential(admin_client, site):
    body = admin_client.get(f"{BASE}/settings/").json()

    for field in body:
        for word in ("password", "secret", "token", "api_key"):
            assert word not in field
