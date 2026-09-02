"""
Functional parity — Public Website / CMS.

This is the one part of the system serving **anonymous** traffic, and OQ-3 set
the threat model: a public read path must not reach learner or financial data.

★ **An unpublished page is publicly readable.** `Cms_page_model::getBySlug()`
serves every public URL (`page/(:any)`) and contains no filter on `publish`:

    public function getBySlug($slug = null) {
        $this->db->select()->from('front_cms_pages');
        if ($slug != null) { $this->db->where('slug', $slug); }
        $query = $this->db->get();
        ...
    }

The column exists, the admin toggles it, and the reader ignores it — the same
shape as module 24's dead `contents.is_active` and module 25's `publish_date`,
which was collected, validated and never read.

★ **The public form writes into the Front Office registers.** `Welcome::page()`
takes an anonymous POST and calls `Visitors_model->add()` and
`complaint_Model->add()`, inserting into module 23's `visitors_book` and
`complaint` with `'source' => 'Online'` — no rate limit, no verification, no
moderation.

★ **An unknown slug is a fatal error, not a 404.** `page($slug)` loads a
'404-page' fallback and then subscripts the falsy `$page['is_homepage']` on the
next line; `read($slug)` does not check at all.

★ **`slug` has no unique constraint** and `publish_date date NOT NULL` holds
**`'0000-00-00'`** on the live Home page row.

Each test states the decision — Preserve, Improve or Deprecate — and proves the
decision, not the legacy behaviour.
"""

from datetime import timedelta

import pytest
from django.db import IntegrityError, models, transaction
from django.utils import timezone

from apps.website.models import (
    ContactMessage,
    ContactStatus,
    Page,
    PublishState,
    WebsiteSettings,
)
from apps.website.services import contact_service, content_service

pytestmark = pytest.mark.django_db

PUBLIC = "/api/v1/website/public"
BASE = "/api/v1/website"


# ------------------------------------------------- ★ the unpublished page


def test_parity_the_public_reader_honours_the_publish_state(
    public_client, draft_page
):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    `getBySlug()` had no `where('publish', 1)`, so a draft was served to anyone
    who knew or guessed its slug.
    """
    response = public_client.get(f"{PUBLIC}/pages/fees-2027/")

    assert response.status_code == 404
    assert "Not announced yet" not in response.content.decode()


def test_parity_there_is_one_place_that_decides_what_is_live(site):
    """
    ★ **Improve** MKS. A public endpoint cannot forget the check, because there
    is no second path to forget it on.
    """
    from apps.website import views

    source = open(views.__file__, encoding="utf-8").read()
    # No public view builds its own queryset; every one goes through the service.
    assert "Page.objects.filter" not in source
    assert "Post.objects.filter" not in source


def test_parity_one_flag_decides_visibility_not_two(site):
    """
    ★ **Deprecate** MKS. `front_cms_pages` carried **both** `publish int(10)`
    and `is_active varchar(10) DEFAULT 'no'` — one read, one dead. The dead
    `varchar(255)` flag is the pattern module 28 measured on 38 of 159 tables.
    """
    field_names = {f.name for f in Page._meta.get_fields()}

    assert "state" in field_names
    assert "is_active" not in field_names
    assert "publish" not in field_names


def test_parity_the_publish_window_is_honoured(public_client, site):
    """
    **Improve** MKS. `publish_date date NOT NULL` had no default and holds
    `'0000-00-00'` on the live Home page row — and nothing read it anyway.
    """
    Page.objects.create(
        title="Next term",
        slug="next-term",
        state=PublishState.PUBLISHED,
        publish_from=timezone.localdate() + timedelta(days=7),
    )

    assert public_client.get(f"{PUBLIC}/pages/next-term/").status_code == 404

    field = Page._meta.get_field("publish_from")
    assert isinstance(field, models.DateField)
    assert field.default is not None, "a page has a real publish date, not 0000-00-00"


# --------------------------------------------------------- ★ the 404 that fataled


def test_parity_an_unknown_slug_is_a_404(public_client, site):
    """
    ★ **Deprecate** MKS.

        $page = $this->cms_page_model->getBySlug($slug);
        if (!$page) { $this->data['page'] = ...getBySlug('404-page'); }
        else        { $this->data['page'] = ...getBySlug($slug); }
        if ($page['is_homepage']) { redirect('frontend'); }

    `$page` is `false` on the branch that just handled it, and the very next
    line subscripts it. The 404 handling is written and defeated one line later.
    """
    response = public_client.get(f"{PUBLIC}/pages/no-such-page/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "page_not_found"


def test_parity_reading_an_unknown_post_is_a_404(public_client, site):
    """★ **Deprecate** MKS. `Welcome::read($slug)` did not check at all."""
    response = public_client.get(f"{PUBLIC}/posts/no-such-post/")

    assert response.status_code == 404


# ------------------------------------------- ★ the public write into staff data


def test_parity_a_submission_reaches_no_staff_register(public_client, site):
    """
    ★ **Deprecate** MKS — the second defect this module exists to fix.

    `Welcome::page()` called `Visitors_model->add()` and
    `complaint_Model->add()` directly from an anonymous POST.
    """
    from apps.helpdesk.models import Complaint, Enquiry, VisitorLog

    public_client.post(
        f"{PUBLIC}/contact/",
        {"name": "Anyone", "email": "a@example.test", "message": "Hello"},
        format="json",
    )

    assert ContactMessage.objects.count() == 1
    assert Enquiry.objects.count() == 0
    assert Complaint.objects.count() == 0
    assert VisitorLog.objects.count() == 0


def test_parity_only_a_named_person_creates_the_record(
    public_client, admin_client, admin_user, site
):
    """
    ★ **Improve** MKS. Accepting is the only path from the public site into a
    staff register, and it is somebody's decision with their name on it.
    """
    from apps.helpdesk.models import Enquiry

    public_client.post(
        f"{PUBLIC}/contact/",
        {"name": "Farai", "email": "f@example.test", "message": "Space in Grade 4?"},
        format="json",
    )
    contact = ContactMessage.objects.get()

    admin_client.post(f"{BASE}/contact-messages/{contact.pk}/accept/")

    contact.refresh_from_db()
    assert contact.handled_by == admin_user
    assert Enquiry.objects.count() == 1
    assert Enquiry.objects.get().source == "website"


def test_parity_the_form_is_rate_limited(public_client, site):
    """
    ★ **Improve** MKS. Legacy had no limit of any kind on a form that wrote
    into staff tables — a script could fill both registers in a minute.
    """
    site.contact_rate_limit_per_hour = 1
    site.save()

    first = public_client.post(
        f"{PUBLIC}/contact/",
        {"name": "A", "email": "a@example.test", "message": "x"},
        format="json",
    )
    second = public_client.post(
        f"{PUBLIC}/contact/",
        {"name": "A", "email": "a@example.test", "message": "x"},
        format="json",
    )

    assert first.status_code == 201
    assert second.status_code == 429
    assert ContactMessage.objects.count() == 1


def test_parity_a_submission_is_traceable(public_client, site):
    """**Improve** MKS. Legacy recorded no address, so a flood could not be traced."""
    public_client.post(
        f"{PUBLIC}/contact/",
        {"name": "A", "email": "a@example.test", "message": "x"},
        format="json",
    )

    assert ContactMessage.objects.get().ip_address is not None


# ----------------------------------------------------- ★ the threat model


def test_parity_no_school_settings_reach_a_public_response(public_client, site):
    """
    ★ **Deprecate** MKS. `Front_Controller` loaded `getSchoolDetail()` on every
    anonymous request, and that query explicitly selects `bank_details1`,
    `bank_details2` and `bank_details3`.

    The bundled theme does not print them, so it was not a live leak — it was
    one template edit away from being one. Here the data is never in scope.
    """
    body = public_client.get(f"{PUBLIC}/").json()

    for field in body:
        assert "bank" not in field.lower()

    # And the shape itself carries nothing from the school settings model —
    # checked against the declared fields, not the source, so a comment
    # explaining the legacy defect does not trip it.
    from apps.website.serializers import PublicSettingsSerializer

    declared = set(PublicSettingsSerializer().get_fields())
    assert declared == set(body)
    for field in declared:
        assert "bank" not in field
        assert "dise" not in field


def test_parity_the_public_serializers_expose_only_website_fields(site):
    """A public shape carries content, not records."""
    from apps.website.serializers import PublicPageSerializer, PublicSettingsSerializer

    for serializer in (PublicPageSerializer, PublicSettingsSerializer):
        for field in serializer.Meta.fields:
            for forbidden in ("learner", "invoice", "payment", "balance", "salary"):
                assert forbidden not in field


def test_parity_the_public_cannot_reach_internal_endpoints(public_client, site):
    """★ The threat model OQ-3 named, tested rather than assumed."""
    for path in (
        "/api/v1/learners/learners/",
        "/api/v1/billing/invoices/",
        "/api/v1/finance/trial-balance/",
        "/api/v1/hr/staff/",
        "/api/v1/website/contact-messages/",
    ):
        assert public_client.get(path).status_code in (401, 403, 404), path


# ------------------------------------------------------------ ★ the schema


def test_parity_a_slug_identifies_one_page(published_page, site):
    """
    ★ **Deprecate** MKS. `slug varchar(200) DEFAULT NULL` with no constraint, so
    two pages could claim one public URL and the database chose which was
    served.
    """
    assert Page._meta.get_field("slug").unique

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Page.objects.create(title="Copy", slug="about-us")


def test_parity_one_page_is_the_home_page(home_page, site):
    """★ **Deprecate** MKS. `is_homepage int(1)` let any number claim it."""
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Page.objects.create(title="Other", slug="other", is_home=True)


# ------------------------------------------------------- ★ the admin gaps


def test_parity_saving_the_navigation_needs_more_than_view(
    teacher_client, published_page
):
    """
    ★ **Deprecate** MKS. `Menus::updateMenu()` — the method that **saves** the
    public navigation — was gated on `can_view`, the weakest flag there is, and
    `additem()`, `deleteMenuItem()` and `delete_image()` had no check at all.
    """
    assert (
        teacher_client.post(
            f"{BASE}/menu-items/",
            {"label": "Injected", "page": published_page.pk},
            format="json",
        ).status_code
        == 403
    )


def test_parity_an_upload_is_permissioned(teacher_client, published_post):
    """
    ★ **Deprecate** MKS. `Events::ajaxupload()` had **no permission check**,
    took `$_FILES['files']`, and attached the images to a `program_id` taken
    straight from POST with no check that the program existed.
    """
    response = teacher_client.post(
        f"{BASE}/post-images/", {"post": published_post.pk}, format="json"
    )

    assert response.status_code == 403


def test_parity_publishing_needs_approve(teacher_client, admin_client, draft_page):
    """
    **Improve** MKS. Putting something in front of the public is its own act,
    and a stronger one than drafting it.
    """
    from apps.website.views import PageViewSet

    assert PageViewSet.permission_action_map["publish"] == "approve"
    assert (
        teacher_client.post(f"{BASE}/pages/{draft_page.pk}/publish/").status_code
        == 403
    )
    assert (
        admin_client.post(f"{BASE}/pages/{draft_page.pk}/publish/").status_code == 200
    )


def test_parity_the_cms_permission_codes_were_the_best_wired_in_mks():
    """
    **Preserve** MKS — recorded because it is the exception worth naming.

    All seven CMS codes (`banner_images`, `event`, `gallery`, `media_manager`,
    `menus`, `notice`, `pages`) **exist in `permission_category`** as rows 61-67
    and every front controller uses its own rather than borrowing — unlike the
    47 controllers of §4.3, and unlike modules 21 and 22 whose codes were absent
    from the database entirely.

    The rebuild keeps that: five codes of its own, none borrowed.
    """
    from apps.website.views import (
        ContactMessageViewSet,
        MenuItemViewSet,
        PageViewSet,
        PostViewSet,
        WebsiteSettingsView,
    )

    modules = {
        view.permission_module
        for view in (
            PageViewSet, PostViewSet, MenuItemViewSet,
            ContactMessageViewSet, WebsiteSettingsView,
        )
    }
    assert modules == {
        "website.page", "website.post", "website.menu",
        "website.contact", "website.settings",
    }
    for module in modules:
        assert module.startswith("website."), "nothing borrowed"


# ------------------------------------------------------- ★ the legacy data


def test_parity_the_legacy_site_had_four_pages():
    """
    **Deprecate** MKS — recorded, not asserted against a live database.

    `front_cms_pages` holds four rows in the production dump: `home`,
    `complain`, `404-page` and `contact-us` — and `home` carries
    `publish_date = '0000-00-00'`. Two of the four exist only to work around the
    framework: a `404-page` row, because the controller could not produce a 404,
    and a `complain` page whose form wrote straight into the staff register.

    Neither is needed here: a 404 is a status code, and a submission is a queued
    message.
    """
    assert Page.objects.count() == 0
