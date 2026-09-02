"""
The public website, and the screens that manage it.

This module has two halves and the boundary between them is the point.

**Public** endpoints answer anonymous traffic. They serve only published
content, they carry only website fields, and exactly one of them writes —
the contact form, into a moderated queue that reaches no staff register until
somebody accepts it.

★ Legacy's public half did the opposite: `getBySlug()` served drafts because it
never filtered on `publish`; `Welcome::page()` wrote straight into
`visitors_book` and `complaint` from an anonymous POST with no rate limit; and
`Front_Controller` loaded `getSchoolDetail()` — which selects the school's
**bank details** — into the scope of every public page render.

**Admin** endpoints are permissioned on `website.*` like everything else.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.website.models import (
    ContactMessage,
    ContactStatus,
    MenuItem,
    Page,
    Post,
    PostImage,
)
from apps.website.serializers import (
    AcceptContactSerializer,
    ContactMessageSerializer,
    ContactSubmissionSerializer,
    MenuItemSerializer,
    MenuNodeSerializer,
    PageSerializer,
    PostImageSerializer,
    PostSerializer,
    PublicPageSerializer,
    PublicPostSerializer,
    PublicSettingsSerializer,
    WebsiteSettingsSerializer,
)
from apps.website.services import contact_service, content_service
from apps.website.services.content_service import WebsiteError


def _error(exc, *, status_code=status.HTTP_400_BAD_REQUEST):
    return build_error(exc.code, exc.message, status_code=status_code)


def _site_off():
    return build_error(
        "site_not_live",
        "The public site is not switched on.",
        status_code=status.HTTP_404_NOT_FOUND,
    )


# =============================================================== public


class PublicBase(APIView):
    """
    Anonymous. Serves published content and nothing else.

    Every subclass reads through `content_service`, which is the single place
    that decides what is live — so a public endpoint cannot forget to check,
    which is exactly what legacy's `getBySlug()` did.
    """

    permission_classes = [AllowAny]
    authentication_classes = []


class PublicSettingsView(PublicBase):
    @extend_schema(responses=PublicSettingsSerializer, auth=[])
    def get(self, request):
        if not content_service.site_is_live():
            return _site_off()
        return Response(
            PublicSettingsSerializer(content_service.settings()).data
        )


class PublicMenuView(PublicBase):
    """The navigation, with links to unpublished pages left out."""

    @extend_schema(responses=MenuNodeSerializer(many=True), auth=[])
    def get(self, request):
        if not content_service.site_is_live():
            return _site_off()
        return Response(content_service.public_menu())


class PublicPageView(PublicBase):
    """
    ★ BR-WEB-001/004. A published page, or a 404.

    Legacy served drafts, and turned an unknown slug into a fatal error by
    subscripting the falsy result one line after handling it.
    """

    @extend_schema(responses=PublicPageSerializer, auth=[])
    def get(self, request, slug):
        if not content_service.site_is_live():
            return _site_off()
        page = content_service.page_by_slug(slug)
        if page is None:
            return build_error(
                "page_not_found",
                "That page does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return Response(PublicPageSerializer(page).data)


class PublicHomeView(PublicBase):
    @extend_schema(responses=PublicPageSerializer, auth=[])
    def get(self, request):
        if not content_service.site_is_live():
            return _site_off()
        page = content_service.home_page()
        if page is None:
            return build_error(
                "no_home_page",
                "No published page is set as the home page.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return Response(PublicPageSerializer(page).data)


class PublicPostListView(PublicBase):
    @extend_schema(
        parameters=[OpenApiParameter("kind", str)],
        responses=PublicPostSerializer(many=True),
        auth=[],
    )
    def get(self, request):
        if not content_service.site_is_live():
            return _site_off()
        try:
            posts = content_service.live_posts(
                kind=request.query_params.get("kind")
            )
        except WebsiteError as exc:
            return _error(exc)
        return Response(
            PublicPostSerializer(
                posts.prefetch_related("images")[:50], many=True
            ).data
        )


class PublicPostView(PublicBase):
    @extend_schema(responses=PublicPostSerializer, auth=[])
    def get(self, request, slug):
        if not content_service.site_is_live():
            return _site_off()
        post = content_service.post_by_slug(slug)
        if post is None:
            return build_error(
                "post_not_found",
                "That item does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return Response(PublicPostSerializer(post).data)


class PublicContactView(PublicBase):
    """
    ★ BR-WEB-003. The one public write path, and it reaches a queue.

    Legacy's form called `Visitors_model->add()` and `complaint_Model->add()`
    directly from an anonymous POST — writing into the school's internal
    registers with no rate limit, no verification and no moderation.

    Throttled twice over: DRF's scoped throttle on the endpoint, and a
    per-address hourly ceiling the school can set.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "contact_form"

    @extend_schema(
        request=ContactSubmissionSerializer, responses={201: None}, auth=[]
    )
    def post(self, request):
        if not content_service.site_is_live():
            return _site_off()

        serializer = ContactSubmissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            contact_service.submit(
                kind=data["kind"],
                name=data["name"],
                email=data.get("email", ""),
                phone=data.get("phone", ""),
                subject=data.get("subject", ""),
                message=data["message"],
                request=request,
            )
        except WebsiteError as exc:
            return _error(
                exc,
                status_code=(
                    status.HTTP_429_TOO_MANY_REQUESTS
                    if exc.code == "rate_limited"
                    else status.HTTP_400_BAD_REQUEST
                ),
            )

        # Deliberately returns nothing about the record. A public caller learns
        # that the message was accepted, not what it became.
        return Response(
            {"accepted": True, "message": "Thank you. We will be in touch."},
            status=status.HTTP_201_CREATED,
        )


# ================================================================ admin


class PublishableViewSet(viewsets.ModelViewSet):
    """Shared publish/unpublish actions."""

    permission_classes = [HasModulePermission]
    permission_action_map = {"publish": "approve", "unpublish": "approve"}

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(request=None, responses=None)
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        """★ Putting something on the public site is its own act."""
        try:
            obj = content_service.publish(obj=self.get_object(), user=request.user)
        except WebsiteError as exc:
            return _error(exc, status_code=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses=None)
    @action(detail=True, methods=["post"])
    def unpublish(self, request, pk=None):
        try:
            obj = content_service.unpublish(obj=self.get_object(), user=request.user)
        except WebsiteError as exc:
            return _error(exc, status_code=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(obj).data)


class PageViewSet(PublishableViewSet):
    queryset = Page.objects.all()
    serializer_class = PageSerializer
    permission_module = "website.page"
    search_fields = ("title", "slug", "body")
    filterset_fields = ("state", "is_home")
    ordering_fields = ("title", "publish_from")
    permission_action_map = {
        **PublishableViewSet.permission_action_map,
        "set_home": "approve",
    }

    @extend_schema(request=None, responses=PageSerializer)
    @action(detail=True, methods=["post"], url_path="set-home")
    def set_home(self, request, pk=None):
        """★ Exactly one page is the home page. Legacy let any number claim it."""
        page = content_service.set_home_page(page=self.get_object(), user=request.user)
        return Response(PageSerializer(page).data)


class PostViewSet(PublishableViewSet):
    queryset = Post.objects.prefetch_related("images").all()
    serializer_class = PostSerializer
    permission_module = "website.post"
    search_fields = ("title", "slug", "summary", "body")
    filterset_fields = ("kind", "state", "is_featured")
    ordering_fields = ("publish_from", "title")


class PostImageViewSet(viewsets.ModelViewSet):
    """
    ★ Legacy's `Events::ajaxupload()` had **no permission check** and attached
    uploads to a `program_id` taken straight from POST.
    """

    queryset = PostImage.objects.select_related("post").all()
    serializer_class = PostImageSerializer
    permission_classes = [HasModulePermission]
    permission_module = "website.post"
    filterset_fields = ("post",)


class MenuItemViewSet(viewsets.ModelViewSet):
    """
    ★ Legacy's `Menus::updateMenu()` — the method that saved the public
    navigation — was gated on `can_view`, and `additem()`, `deleteMenuItem()`
    and `delete_image()` had no check at all.
    """

    queryset = MenuItem.objects.select_related("page").all()
    serializer_class = MenuItemSerializer
    permission_classes = [HasModulePermission]
    permission_module = "website.menu"
    search_fields = ("label",)
    filterset_fields = ("is_active", "parent")
    ordering_fields = ("sequence", "label")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class ContactMessageViewSet(viewsets.ReadOnlyModelViewSet):
    """
    The moderation queue.

    ★ Nothing here has touched the Front Office. Accepting a message is what
    creates an enquiry or a complaint, and that is a named person's act — which
    is the whole difference from legacy, where an anonymous POST wrote the row
    itself.
    """

    queryset = ContactMessage.objects.select_related("handled_by").all()
    serializer_class = ContactMessageSerializer
    permission_classes = [HasModulePermission]
    permission_module = "website.contact"
    search_fields = ("name", "email", "subject", "message")
    filterset_fields = ("status", "kind")
    ordering_fields = ("created_at",)
    permission_action_map = {"accept": "approve", "spam": "change"}

    @extend_schema(request=AcceptContactSerializer, responses=ContactMessageSerializer)
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        """★ The only path from the public site into a staff register."""
        from apps.academics.models import ClassLevel

        serializer = AcceptContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        raw = serializer.validated_data.get("class_level")

        class_level = None
        if raw:
            class_level = ClassLevel.objects.filter(pk=raw).first()
            if class_level is None:
                return build_error(
                    "unknown_class_level",
                    "That class level does not exist.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

        try:
            contact = contact_service.accept(
                contact=self.get_object(), user=request.user, class_level=class_level
            )
        except WebsiteError as exc:
            return _error(exc, status_code=status.HTTP_409_CONFLICT)
        return Response(ContactMessageSerializer(contact).data)

    @extend_schema(request=None, responses=ContactMessageSerializer)
    @action(detail=True, methods=["post"])
    def spam(self, request, pk=None):
        try:
            contact = contact_service.mark_spam(
                contact=self.get_object(), user=request.user
            )
        except WebsiteError as exc:
            return _error(exc, status_code=status.HTTP_409_CONFLICT)
        return Response(ContactMessageSerializer(contact).data)


class WebsiteSettingsView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "website.settings"
    permission_action_map = {"get": "view", "patch": "change"}

    @extend_schema(responses=WebsiteSettingsSerializer)
    def get(self, request):
        return Response(
            WebsiteSettingsSerializer(content_service.settings()).data
        )

    @extend_schema(
        request=WebsiteSettingsSerializer, responses=WebsiteSettingsSerializer
    )
    def patch(self, request):
        serializer = WebsiteSettingsSerializer(
            content_service.settings(), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)
