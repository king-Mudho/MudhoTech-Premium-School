from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ContactMessageViewSet,
    MenuItemViewSet,
    PageViewSet,
    PostImageViewSet,
    PostViewSet,
    PublicContactView,
    PublicHomeView,
    PublicMenuView,
    PublicPageView,
    PublicPostListView,
    PublicPostView,
    PublicSettingsView,
    WebsiteSettingsView,
)

app_name = "website"

router = DefaultRouter()
router.register("pages", PageViewSet, basename="page")
router.register("posts", PostViewSet, basename="post")
router.register("post-images", PostImageViewSet, basename="post-image")
router.register("menu-items", MenuItemViewSet, basename="menu-item")
router.register("contact-messages", ContactMessageViewSet, basename="contact-message")

# ★ The public half, under its own prefix so the boundary is visible in the URL
# and in the router table. Everything below `public/` answers anonymous traffic
# and serves published content only.
public = [
    path("", PublicSettingsView.as_view(), name="public-settings"),
    path("menu/", PublicMenuView.as_view(), name="public-menu"),
    path("home/", PublicHomeView.as_view(), name="public-home"),
    path("posts/", PublicPostListView.as_view(), name="public-posts"),
    path("posts/<slug:slug>/", PublicPostView.as_view(), name="public-post"),
    path("contact/", PublicContactView.as_view(), name="public-contact"),
    path("pages/<slug:slug>/", PublicPageView.as_view(), name="public-page"),
]

urlpatterns = [
    path("public/", include(public)),
    path("settings/", WebsiteSettingsView.as_view(), name="settings"),
    path("", include(router.urls)),
]
