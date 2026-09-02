"""
The public website.

This is the one part of the system serving **anonymous** traffic, so it gets its
own threat model: a public read path must not reach learner or financial data,
and it must not be a write path into staff-facing registers.

★ **An unpublished page is publicly readable.** `Cms_page_model::getBySlug()` —
the function behind every public URL (`page/(:any)`) — is:

    public function getBySlug($slug = null) {
        $this->db->select()->from('front_cms_pages');
        if ($slug != null) { $this->db->where('slug', $slug); }
        ...
    }

There is **no filter on `publish`**. The column exists, the admin toggles it,
and the public reader ignores it entirely — so a draft is served to anyone who
knows or guesses its slug. The same shape as module 24's dead `contents.is_active`
and module 25's `publish_date`, which was collected, validated and never read.

★ **The public contact form writes straight into the Front Office registers.**
`Welcome::page()` takes an anonymous POST and calls `Visitors_model->add()` and
`complaint_Model->add()`, inserting rows into module 23's `visitors_book` and
`complaint` tables with `'source' => 'Online'`. No rate limit, no verification,
no moderation: anonymous internet traffic writes directly into staff-facing
data.

★ **An unknown page URL is a fatal error, not a 404.**

    $page = $this->cms_page_model->getBySlug($slug);
    if (!$page) { $this->data['page'] = $this->cms_page_model->getBySlug('404-page'); }
    else        { $this->data['page'] = $this->cms_page_model->getBySlug($slug); }
    if ($page['is_homepage']) { redirect('frontend'); }

`$page` is `false` on the branch that just handled it, and the very next line
subscripts it. The 404 handling is written and defeated one line later.
`read($slug)` does not check at all.

★ **`slug` has no unique constraint**, so two pages can claim one public URL and
the database decides which is served. And `publish_date date NOT NULL` with no
default holds **`'0000-00-00'`** on the live Home page row.

BR-WEB-001  A page is public only when it is published and inside its window.
BR-WEB-002  A slug identifies exactly one page.
BR-WEB-003  A public form writes to a moderated queue, never into a staff
            register.
BR-WEB-004  An unknown slug is a 404, not an error.
"""

from django.db import models
from django.utils import timezone

from apps.core.models import AuditedModel, TimeStampedModel
from apps.schoolsettings.models import SingletonModel


class PublishState(models.TextChoices):
    """
    ★ One flag, not two. `front_cms_pages` carried **both** `publish int(10)` and
    `is_active varchar(10) DEFAULT 'no'` — one read, one dead.
    """

    DRAFT = "draft", "Draft"
    PUBLISHED = "published", "Published"
    ARCHIVED = "archived", "Archived"


class PublishableQuerySet(models.QuerySet):
    def live(self, *, on=None):
        """
        ★ BR-WEB-001. What the public may actually see.

        The single place that decides it, so a public endpoint cannot forget —
        which is precisely what `getBySlug()` did.
        """
        on = on or timezone.localdate()
        return self.filter(state=PublishState.PUBLISHED, publish_from__lte=on).filter(
            models.Q(publish_until__isnull=True) | models.Q(publish_until__gte=on)
        )


class Publishable(AuditedModel):
    """Shared publishing state, so every public-facing thing answers the same way."""

    state = models.CharField(
        max_length=10, choices=PublishState.choices, default=PublishState.DRAFT,
        db_index=True,
    )
    publish_from = models.DateField(default=timezone.localdate)
    publish_until = models.DateField(null=True, blank=True)

    objects = PublishableQuerySet.as_manager()

    class Meta:
        abstract = True

    @property
    def is_live(self):
        on = timezone.localdate()
        if self.state != PublishState.PUBLISHED or self.publish_from > on:
            return False
        return self.publish_until is None or self.publish_until >= on


class Page(Publishable):
    """
    A page on the public site. Legacy `front_cms_pages`.

    ★ BR-WEB-002. `slug` is unique here. Legacy's was
    `varchar(200) DEFAULT NULL` with no constraint, so two pages could claim one
    URL and the database chose which was served.
    """

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True, db_index=True)
    body = models.TextField(blank=True)

    #: Exactly one page is the home page — enforced by a constraint, not hoped
    #: for. Legacy's `is_homepage int(1)` let any number of pages claim it.
    is_home = models.BooleanField(default=False)
    show_sidebar = models.BooleanField(default=False)

    meta_title = models.CharField(max_length=250, blank=True)
    meta_description = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ("title",)
        constraints = [
            models.UniqueConstraint(
                fields=("is_home",),
                condition=models.Q(is_home=True),
                name="only_one_home_page",
            )
        ]
        indexes = [models.Index(fields=("state", "publish_from"))]

    def __str__(self):
        return self.title


class PostKind(models.TextChoices):
    """
    Legacy's `front_cms_programs` held news, events and gallery albums in one
    table keyed by a `category` string. The kinds are the same; the key is not a
    string comparison.
    """

    NEWS = "news", "News"
    EVENT = "event", "Event"
    GALLERY = "gallery", "Gallery album"


class Post(Publishable):
    """A news item, event or gallery album. Legacy `front_cms_programs`."""

    kind = models.CharField(max_length=10, choices=PostKind.choices, db_index=True)
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True, db_index=True)
    summary = models.CharField(max_length=400, blank=True)
    body = models.TextField(blank=True)
    feature_image = models.ImageField(upload_to="website/posts/", null=True, blank=True)

    #: Events only.
    event_starts_on = models.DateField(null=True, blank=True)
    event_ends_on = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)

    is_featured = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ("-publish_from", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(event_ends_on__isnull=True)
                | models.Q(event_starts_on__isnull=True)
                | models.Q(event_ends_on__gte=models.F("event_starts_on")),
                name="event_ends_after_it_starts",
            )
        ]

    def __str__(self):
        return self.title


class PostImage(TimeStampedModel):
    """
    A photo on a post.

    ★ Legacy's `Events::ajaxupload()` took `$_FILES['files']` and a `program_id`
    **straight from POST**, with **no permission check**, and attached the
    images to whatever id was sent. Here an image belongs to a post reached
    through a permissioned endpoint.
    """

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="website/posts/")
    caption = models.CharField(max_length=200, blank=True)
    sequence = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("sequence", "id")

    def __str__(self):
        return f"Image on {self.post_id}"


class MenuItem(AuditedModel):
    """
    One entry in the public navigation. Legacy `front_cms_menu_items`.

    ★ Legacy's `Menus::updateMenu()` — the method that **saves** the navigation —
    was gated on `can_view`, the weakest flag there is. `additem()`,
    `deleteMenuItem()` and `delete_image()` had no check at all.
    """

    label = models.CharField(max_length=100)
    #: Either a page on this site, or a link off it. Never both.
    page = models.ForeignKey(
        Page, null=True, blank=True, on_delete=models.CASCADE, related_name="menu_items"
    )
    external_url = models.URLField(max_length=500, blank=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )
    sequence = models.PositiveIntegerField(default=0)
    opens_in_new_tab = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("sequence", "label")
        constraints = [
            # A menu item that points nowhere is a broken link waiting to be
            # clicked; one that points two ways is ambiguous.
            models.CheckConstraint(
                condition=(
                    models.Q(page__isnull=False, external_url="")
                    | models.Q(page__isnull=True) & ~models.Q(external_url="")
                ),
                name="menu_item_points_one_way",
            )
        ]

    def __str__(self):
        return self.label


class ContactStatus(models.TextChoices):
    NEW = "new", "New"
    #: Turned into a Front Office record by a member of staff.
    ACCEPTED = "accepted", "Accepted"
    SPAM = "spam", "Spam"


class ContactKind(models.TextChoices):
    ENQUIRY = "enquiry", "Enquiry"
    COMPLAINT = "complaint", "Complaint"


class ContactMessage(TimeStampedModel):
    """
    Something an anonymous visitor sent through the public form.

    ★ BR-WEB-003 — the defect this exists to fix. `Welcome::page()` called
    `Visitors_model->add()` and `complaint_Model->add()` directly from an
    anonymous POST, inserting rows into the school's **internal** visitor book
    and complaint register with no rate limit, no verification and no
    moderation.

    Here a submission lands in its own queue and stays there until a member of
    staff accepts it. Only then does anything appear in the Front Office
    registers module 23 owns.
    """

    kind = models.CharField(
        max_length=10, choices=ContactKind.choices, default=ContactKind.ENQUIRY
    )
    name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    subject = models.CharField(max_length=200, blank=True)
    message = models.TextField()

    status = models.CharField(
        max_length=10, choices=ContactStatus.choices, default=ContactStatus.NEW,
        db_index=True,
    )
    #: Kept so a flood can be traced, and so the rate limit has something to
    #: count. Legacy recorded neither.
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    handled_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="contact_messages_handled",
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    #: What it became, when it was accepted.
    enquiry = models.ForeignKey(
        "helpdesk.Enquiry", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    complaint = models.ForeignKey(
        "helpdesk.Complaint", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=("status", "created_at"))]

    def __str__(self):
        return f"{self.name}: {self.subject or self.kind}"


class WebsiteSettings(SingletonModel):
    """
    How the public site presents itself.

    ★ No credential here, and nothing from `sch_settings`. Legacy's
    `Front_Controller` loaded `getSchoolDetail()` on every anonymous request,
    and that query explicitly selects **`bank_details1`, `bank_details2` and
    `bank_details3`** — the school's banking details, placed in the scope of a
    public page render. The bundled theme does not print them, so it is not a
    live leak; it is one template edit away from being one.
    """

    is_live = models.BooleanField(
        default=False, help_text="Whether the public site answers at all."
    )
    site_name = models.CharField(max_length=150, blank=True)
    tagline = models.CharField(max_length=250, blank=True)
    logo = models.ImageField(upload_to="website/", null=True, blank=True)

    #: Where a contact submission is notified to. Not a credential.
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=300, blank=True)

    facebook_url = models.URLField(max_length=300, blank=True)
    twitter_url = models.URLField(max_length=300, blank=True)
    instagram_url = models.URLField(max_length=300, blank=True)
    youtube_url = models.URLField(max_length=300, blank=True)

    footer_text = models.CharField(max_length=500, blank=True)

    #: Submissions per hour from one address before the form stops accepting.
    #: Legacy had no limit of any kind on a form that wrote to staff tables.
    contact_rate_limit_per_hour = models.PositiveIntegerField(default=5)

    class Meta:
        verbose_name_plural = "website settings"

    def __str__(self):
        return self.site_name or "Website settings"
