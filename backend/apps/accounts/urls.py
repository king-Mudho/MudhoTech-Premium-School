from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AuditEventViewSet,
    CsrfView,
    LoginEventViewSet,
    LoginView,
    LogoutView,
    MeView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    PermissionGroupViewSet,
    RoleViewSet,
    UserAdminViewSet,
)

app_name = "accounts"

router = DefaultRouter()
router.register("roles", RoleViewSet, basename="role")
router.register("permission-groups", PermissionGroupViewSet, basename="permission-group")
# Module 28 — administration. Users are read-only as a viewset: every change
# goes through a named action, because each one is an event worth recording.
router.register("users", UserAdminViewSet, basename="user")
router.register("login-events", LoginEventViewSet, basename="login-event")
router.register("audit-events", AuditEventViewSet, basename="audit-event")

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="csrf"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", MeView.as_view(), name="me"),
    path("password/change/", PasswordChangeView.as_view(), name="password-change"),
    path("password/reset/", PasswordResetRequestView.as_view(), name="password-reset"),
    path(
        "password/reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path("", include(router.urls)),
]
