from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.core.mail import send_mail
from django.conf import settings
from django.middleware.csrf import get_token
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission

from .models import PermissionGroup, Role
from .serializers import (
    CurrentUserSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PermissionGroupSerializer,
    RoleSerializer,
)
from .services import auth_service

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
                "detail": "If that account exists, a reset link has been sent.",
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
