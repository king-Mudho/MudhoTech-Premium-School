from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.core.mail import send_mail
from django.conf import settings
from django.middleware.csrf import get_token
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission

from .models import PermissionGroup, Role, User
from .serializers import (
    AccountSummarySerializer,
    AuditEventSerializer,
    CreateUserSerializer,
    CurrentUserSerializer,
    DeactivateSerializer,
    FailedAttemptsSerializer,
    LoginEventSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PermissionGroupSerializer,
    ResetPasswordSerializer,
    RoleSerializer,
    SetRolesSerializer,
    UserAdminSerializer,
)
from .services import audit_service, auth_service, user_admin_service
from .services.user_admin_service import UserAdminError

_STATUS_BY_AUTH_CODE = {
    "invalid_credentials": status.HTTP_401_UNAUTHORIZED,
    "account_disabled": status.HTTP_403_FORBIDDEN,
    "account_locked": status.HTTP_423_LOCKED,
    "invalid_token": status.HTTP_400_BAD_REQUEST,
}


class CsrfView(APIView):
    """Issues the CSRF cookie the SPA needs before its first unsafe request."""

    permission_classes = [AllowAny]

    @extend_schema(summary="Obtain CSRF token", responses={200: dict}, auth=[])
    def get(self, request):
        return Response({"csrf_token": get_token(request)})


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(
        summary="Log in",
        request=LoginSerializer,
        responses={200: CurrentUserSerializer},
        auth=[],
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            result = auth_service.login(
                request,
                serializer.validated_data["username"],
                serializer.validated_data["password"],
            )
        except auth_service.AuthError as exc:
            return build_error(
                exc.code,
                exc.message,
                status_code=_STATUS_BY_AUTH_CODE.get(
                    exc.code, status.HTTP_400_BAD_REQUEST
                ),
            )

        django_login(request, result.user)
        return Response(CurrentUserSerializer(result.user).data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Log out", request=None, responses={204: None})
    def post(self, request):
        django_logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    """Identity plus the resolved permission map the frontend navigates from."""

    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Current user", responses={200: CurrentUserSerializer})
    def get(self, request):
        return Response(CurrentUserSerializer(request.user).data)


class PasswordChangeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Change own password",
        request=PasswordChangeSerializer,
        responses={204: None},
    )
    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        try:
            user = auth_service.change_password(
                request.user,
                serializer.validated_data["current_password"],
                serializer.validated_data["new_password"],
            )
        except auth_service.AuthError as exc:
            return build_error(
                exc.code,
                exc.message,
                status_code=_STATUS_BY_AUTH_CODE.get(
                    exc.code, status.HTTP_400_BAD_REQUEST
                ),
            )
        # Keep the caller signed in after their own password change.
        django_login(request, user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @extend_schema(
        summary="Request a password reset",
        request=PasswordResetRequestSerializer,
        responses={202: dict},
        auth=[],
    )
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user, raw_token = auth_service.issue_password_reset(
            serializer.validated_data["username_or_email"]
        )
        if user and raw_token and user.email:
            send_mail(
                subject="Reset your MudhoTech Premium School password",
                message=(
                    "Use this token to reset your password. It expires in "
                    f"{auth_service.RESET_TOKEN_TTL_HOURS} hours.\n\n{raw_token}\n\n"
                    "If you did not request this, ignore this message."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )

        # BR-AUTH-005: identical response whether or not the account exists.
        return Response(
            {
                "detail": "If an eligible account exists, check for reset instructions or contact an administrator.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @extend_schema(
        summary="Confirm a password reset",
        request=PasswordResetConfirmSerializer,
        responses={204: None},
        auth=[],
    )
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            auth_service.confirm_password_reset(
                serializer.validated_data["token"],
                serializer.validated_data["new_password"],
            )
        except auth_service.AuthError as exc:
            return build_error(
                exc.code,
                exc.message,
                status_code=_STATUS_BY_AUTH_CODE.get(
                    exc.code, status.HTTP_400_BAD_REQUEST
                ),
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PermissionGroupViewSet(viewsets.ReadOnlyModelViewSet):
    """The permission catalogue — what a role *can* be granted."""

    queryset = (
        PermissionGroup.objects.filter(is_active=True)
        .prefetch_related("modules")
        .order_by("sequence", "name")
    )
    serializer_class = PermissionGroupSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.role"


class RoleViewSet(viewsets.ModelViewSet):
    queryset = Role.objects.prefetch_related("permissions__module").order_by("name")
    serializer_class = RoleSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.role"

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        role = self.get_object()
        if role.is_system:
            return build_error(
                "protected_role",
                "System roles cannot be deleted.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


# ------------------------------------------------- module 28: administration


class UserAdminViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Administering user accounts.

    ★ MKS had no such screen. Accounts appeared as a side effect of admitting a
    learner or hiring staff, and `Staff_model::checkLogin()` loaded **only the
    first role** — so a user holding two silently exercised one, and Teacher,
    Accountant and Librarian sat on **zero permission rows** and could not work.

    Read-only as a viewset: every change goes through a named action, because
    each one is an event worth recording.
    """

    serializer_class = UserAdminSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.user"
    search_fields = ("username", "email", "first_name", "last_name")
    filterset_fields = ("is_active", "user_type", "is_superuser")
    ordering_fields = ("username", "last_login", "created_at")
    permission_action_map = {
        "summary": "view",
        "create_user": "add",
        "set_roles": "change",
        "activate": "change",
        "unlock": "change",
        # ★ Deactivating an account and setting somebody's password are the two
        # acts that most change who can do what. They need `approve`.
        "deactivate": "approve",
        "reset_password": "approve",
    }

    def get_queryset(self):
        return User.objects.prefetch_related("roles").all()

    @extend_schema(responses=AccountSummarySerializer)
    @action(detail=False, methods=["get"])
    def summary(self, request):
        return Response(user_admin_service.account_summary())

    @extend_schema(request=CreateUserSerializer, responses=UserAdminSerializer)
    @action(detail=False, methods=["post"], url_path="create")
    def create_user(self, request):
        serializer = CreateUserSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            user = user_admin_service.create_user(
                username=data["username"],
                email=data.get("email"),
                first_name=data.get("first_name", ""),
                last_name=data.get("last_name", ""),
                user_type=data.get("user_type", "staff"),
                roles=list(Role.objects.filter(pk__in=data.get("roles", []))),
                password=data.get("password") or None,
                actor=request.user,
                request=request,
            )
        except UserAdminError as exc:
            return _admin_error(exc)
        return Response(
            UserAdminSerializer(user).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=SetRolesSerializer, responses=UserAdminSerializer)
    @action(detail=True, methods=["post"], url_path="roles")
    def set_roles(self, request, pk=None):
        serializer = SetRolesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        chosen = Role.objects.filter(pk__in=serializer.validated_data["roles"])

        try:
            user = user_admin_service.set_roles(
                user=self.get_object(),
                roles=list(chosen),
                actor=request.user,
                request=request,
            )
        except UserAdminError as exc:
            return _admin_error(exc)
        return Response(UserAdminSerializer(user).data)

    @extend_schema(request=DeactivateSerializer, responses=UserAdminSerializer)
    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        serializer = DeactivateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = user_admin_service.deactivate(
                user=self.get_object(),
                reason=serializer.validated_data.get("reason", ""),
                actor=request.user,
                request=request,
            )
        except UserAdminError as exc:
            return _admin_error(exc)
        return Response(UserAdminSerializer(user).data)

    @extend_schema(request=None, responses=UserAdminSerializer)
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        try:
            user = user_admin_service.activate(
                user=self.get_object(), actor=request.user, request=request
            )
        except UserAdminError as exc:
            return _admin_error(exc)
        return Response(UserAdminSerializer(user).data)

    @extend_schema(request=None, responses=UserAdminSerializer)
    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        try:
            user = user_admin_service.unlock(
                user=self.get_object(), actor=request.user, request=request
            )
        except UserAdminError as exc:
            return _admin_error(exc)
        return Response(UserAdminSerializer(user).data)

    @extend_schema(request=ResetPasswordSerializer, responses=UserAdminSerializer)
    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = user_admin_service.reset_password(
                user=self.get_object(),
                password=serializer.validated_data["password"],
                actor=request.user,
                request=request,
            )
        except UserAdminError as exc:
            return _admin_error(exc)
        return Response(UserAdminSerializer(user).data)


#: Codes that mean "the system is not in a state where that makes sense",
#: rather than "what you sent was malformed".
_ADMIN_CONFLICTS = frozenset(
    {
        "username_taken",
        "email_taken",
        "already_active",
        "already_inactive",
        "not_locked",
        "cannot_deactivate_yourself",
        "would_lock_yourself_out",
    }
)


def _admin_error(exc):
    return build_error(
        exc.code,
        exc.message,
        status_code=(
            status.HTTP_409_CONFLICT
            if exc.code in _ADMIN_CONFLICTS
            else status.HTTP_400_BAD_REQUEST
        ),
    )


class LoginEventViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Every sign-in attempt, successful or not.

    ★ Legacy's `userlog` recorded **only successes** — so a run of failed
    attempts left no trace, which is the one thing a login log exists to show.
    `admin/Userlog.php` displayed every user's email, IP and user agent with
    **no permission check across its two methods**, while the `user_log` code
    existed in the database and was checked by nothing.
    """

    serializer_class = LoginEventSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.audit_log"
    search_fields = ("username", "ip_address")
    filterset_fields = ("outcome", "user")
    ordering_fields = ("occurred_at",)
    permission_action_map = {"failed": "view"}

    def get_queryset(self):
        return audit_service.login_history()

    @extend_schema(
        parameters=[OpenApiParameter("threshold", int)],
        responses=FailedAttemptsSerializer,
    )
    @action(detail=False, methods=["get"])
    def failed(self, request):
        """★ Usernames with repeated failures — unanswerable in legacy."""
        raw = request.query_params.get("threshold", "3")
        try:
            threshold = int(raw)
        except ValueError:
            return build_error(
                "invalid_threshold",
                "threshold must be a whole number.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return Response(audit_service.failed_attempts(threshold=max(threshold, 1)))


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Who was given what, and by whom.

    ★ Legacy had no equivalent at all: a role gaining the finance permissions
    left no record anywhere.
    """

    serializer_class = AuditEventSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.audit_log"
    search_fields = ("summary", "actor_label", "target_label")
    filterset_fields = ("action", "actor", "target")
    ordering_fields = ("occurred_at",)

    def get_queryset(self):
        return audit_service.audit_history()
