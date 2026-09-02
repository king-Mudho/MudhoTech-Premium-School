"""
What the public may see.

★ BR-WEB-001 — the defect this module exists to fix. `Cms_page_model::getBySlug()`
served every public URL and **never filtered on `publish`**, so a draft page was
readable by anyone who knew or guessed its slug.

Every public read goes through `live_pages()` / `live_posts()` here. There is no
second path, so there is nothing to forget.
"""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.website.models import (
    ContactMessage,
    MenuItem,
    Page,
    Post,
    PostKind,
    PublishState,
    WebsiteSettings,
)


class WebsiteError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def settings():
    return WebsiteSettings.load()


def site_is_live() -> bool:
    """
    The whole public site can be switched off, and then nothing is served.

    Legacy had `is_active_front_cms`, and honoured it — one of the few flags it
    did read. Preserved.
    """
    return settings().is_live


# --------------------------------------------------------------- public reads


def live_pages(*, on=None):
    """★ BR-WEB-001. Published, and inside its window."""
    return Page.objects.live(on=on)


def live_posts(*, kind=None, on=None):
    queryset = Post.objects.live(on=on)
    if kind:
        if kind not in PostKind.values:
            raise WebsiteError(
                "unknown_kind",
                f"'{kind}' is not a kind of post. Choose one of: "
                + ", ".join(PostKind.values),
            )
        queryset = queryset.filter(kind=kind)
    return queryset


def page_by_slug(slug, *, on=None):
    """
    ★ BR-WEB-004. Returns None for an unknown or unpublished slug.

    Legacy's `Welcome::page()` loaded a '404-page' fallback and then subscripted
    the falsy `$page` on the very next line, so an unknown slug was a fatal
    error rather than a 404 — the handling was written and defeated immediately.
    """
    return live_pages(on=on).filter(slug=slug).first()


def post_by_slug(slug, *, on=None):
    return live_posts(on=on).filter(slug=slug).first()


def home_page(*, on=None):
    return live_pages(on=on).filter(is_home=True).first()


def public_menu(*, on=None):
    """
    The navigation, with items pointing at unpublished pages left out.

    A menu entry to a draft is a public link to a 404 — the shape module 26
    found in the Fixed Assets Reports submenu, here prevented in the data.
    """
    live_page_ids = set(live_pages(on=on).values_list("id", flat=True))
    items = (
        MenuItem.objects.filter(is_active=True)
        .select_related("page")
        .order_by("sequence", "label")
    )

    def usable(item):
        if item.page_id is not None:
            return item.page_id in live_page_ids
        return bool(item.external_url)

    tops = [i for i in items if i.parent_id is None and usable(i)]
    return [
        {
            "id": item.id,
            "label": item.label,
            "url": _url_for(item),
            "opens_in_new_tab": item.opens_in_new_tab,
            "children": [
                {
                    "id": child.id,
                    "label": child.label,
                    "url": _url_for(child),
                    "opens_in_new_tab": child.opens_in_new_tab,
                }
                for child in items
                if child.parent_id == item.id and usable(child)
            ],
        }
        for item in tops
    ]


def _url_for(item):
    if item.page_id is not None:
        return f"/{item.page.slug}"
    return item.external_url


# ------------------------------------------------------------ editing


@transaction.atomic
def publish(*, obj, user=None):
    """Make something public. Nothing is public until this has been called."""
    if obj.state == PublishState.PUBLISHED:
        raise WebsiteError("already_published", f"{obj} is already published.")
    if obj.publish_until and obj.publish_until < timezone.localdate():
        raise WebsiteError(
            "window_has_passed",
            "That would be published into a window that has already closed.",
        )
    obj.state = PublishState.PUBLISHED
    obj.updated_by = user
    obj.save(update_fields=["state", "updated_by", "updated_at"])
    return obj


@transaction.atomic
def unpublish(*, obj, user=None):
    """
    Take something off the public site without destroying it.

    ★ And this actually works, because the public reader consults the state.
    """
    if obj.state == PublishState.DRAFT:
        raise WebsiteError("already_draft", f"{obj} is not published.")
    obj.state = PublishState.DRAFT
    obj.updated_by = user
    obj.save(update_fields=["state", "updated_by", "updated_at"])
    return obj


@transaction.atomic
def set_home_page(*, page, user=None):
    """
    ★ Exactly one page is the home page.

    Legacy's `is_homepage int(1)` let any number of pages claim it, and
    `Welcome::index()` took the first the database returned.
    """
    Page.objects.filter(is_home=True).exclude(pk=page.pk).update(is_home=False)
    page.is_home = True
    page.updated_by = user
    page.save(update_fields=["is_home", "updated_by", "updated_at"])
    return page
