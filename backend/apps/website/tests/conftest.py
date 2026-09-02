from datetime import date, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.website.models import (
    ContactKind,
    ContactMessage,
    MenuItem,
    Page,
    Post,
    PostKind,
    PublishState,
)
from apps.website.services import content_service


@pytest.fixture
def site(db, seeded):
    """The public site, switched on."""
    settings = content_service.settings()
    settings.is_live = True
    settings.site_name = "Chikafu Primary"
    settings.contact_email = "office@school.test"
    settings.save()
    return settings


@pytest.fixture
def published_page(site):
    return Page.objects.create(
        title="About us",
        slug="about-us",
        body="<p>We opened in 1974.</p>",
        state=PublishState.PUBLISHED,
        publish_from=timezone.localdate() - timedelta(days=1),
    )


@pytest.fixture
def draft_page(site):
    """
    ★ The page legacy would have served to anyone who guessed the slug.
    """
    return Page.objects.create(
        title="Fees going up",
        slug="fees-2027",
        body="<p>Not announced yet.</p>",
        state=PublishState.DRAFT,
    )


@pytest.fixture
def home_page(site):
    return Page.objects.create(
        title="Home",
        slug="home",
        body="<p>Welcome.</p>",
        is_home=True,
        state=PublishState.PUBLISHED,
        publish_from=timezone.localdate() - timedelta(days=30),
    )


@pytest.fixture
def published_post(site):
    return Post.objects.create(
        kind=PostKind.NEWS,
        title="Sports day",
        slug="sports-day",
        summary="Friday.",
        state=PublishState.PUBLISHED,
        publish_from=timezone.localdate() - timedelta(days=2),
    )


@pytest.fixture
def draft_post(site):
    return Post.objects.create(
        kind=PostKind.EVENT,
        title="Staff outing",
        slug="staff-outing",
        state=PublishState.DRAFT,
    )


@pytest.fixture
def menu(published_page, draft_page):
    """One item to a live page, one to a draft, one external."""
    MenuItem.objects.create(label="About", page=published_page, sequence=1)
    MenuItem.objects.create(label="Fees", page=draft_page, sequence=2)
    MenuItem.objects.create(
        label="Ministry", external_url="https://example.test", sequence=3
    )
    return MenuItem.objects.all()


@pytest.fixture
def contact(site):
    return ContactMessage.objects.create(
        kind=ContactKind.ENQUIRY,
        name="Farai Chikafu",
        email="farai@home.test",
        message="Do you have space in Grade 4?",
    )


# ------------------------------------------------------------------- clients


@pytest.fixture
def public_client():
    """Anonymous. No credentials, ever."""
    return APIClient()


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def admin_client(db, seeded):
    user = User.objects.create_user(username="web-adm", password="x")
    user.roles.add(Role.objects.get(code="admin"))
    return _client(user)


@pytest.fixture
def admin_user(admin_client):
    return User.objects.get(username="web-adm")


@pytest.fixture
def teacher_client(db, seeded):
    """Holds no `website.*` grant — the fail-closed case."""
    user = User.objects.create_user(username="web-tch", password="x")
    user.roles.add(Role.objects.get(code="teacher"))
    return _client(user)


@pytest.fixture
def complaint_type(db, seeded):
    from apps.helpdesk.models import ComplaintType

    return ComplaintType.objects.create(name="General", is_active=True)
