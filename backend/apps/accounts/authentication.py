"""Session authentication with a server-side temporary-password restriction."""

from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied
from drf_spectacular.authentication import SessionScheme


class PasswordChangeRequired(PermissionDenied):
    default_detail = "You must change your password before using the system."
    default_code = "password_change_required"


class SchoolSessionAuthentication(SessionAuthentication):
    # These endpoints let a user inspect their session, replace their password,
    # recover their account, or sign out without unlocking the rest of the API.
    allowed_views = {
        "v1:accounts:csrf", "v1:accounts:login", "v1:accounts:logout",
        "v1:accounts:me", "v1:accounts:password-change",
        "v1:accounts:password-reset", "v1:accounts:password-reset-confirm",
    }

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is not None:
            user, _ = result
            match = request.resolver_match
            if user.must_change_password and (not match or match.view_name not in self.allowed_views):
                raise PasswordChangeRequired()
        return result


class SchoolSessionScheme(SessionScheme):
    """Describe the custom authenticator as the same session-cookie scheme."""

    target_class = "apps.accounts.authentication.SchoolSessionAuthentication"
    priority = 0
