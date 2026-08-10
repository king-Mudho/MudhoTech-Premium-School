"""
Shared permission base classes.

The legacy authorization model is deliberately NOT carried forward. In MKS, 47
controllers — including the entire finance suite and the medical records module —
gated on the Academics `class` permission because they were never given
permissions of their own, and Super Admin was a hardcoded comparison against the
string 'Super Admin'. Here, every module declares its own codenames and superuser
status is an explicit flag.

Usage:

    class InvoiceViewSet(ModelViewSet):
        permission_classes = [HasModulePermission]
        permission_module = "billing.invoice"
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission

# HTTP method -> action verb. `approve` is not reachable by method alone; views
# that need it declare `permission_action_map`.
_METHOD_ACTIONS = {
    "GET": "view",
    "HEAD": "view",
    "OPTIONS": "view",
    "POST": "add",
    "PUT": "change",
    "PATCH": "change",
    "DELETE": "delete",
}


class HasModulePermission(BasePermission):
    """
    Checks `<permission_module>.<action>` against the user's resolved permissions.

    The view must set `permission_module` (e.g. "billing.invoice"). Views may
    override the derived action per DRF action name via `permission_action_map`,
    e.g. {"approve": "approve"}.

    A view may also override the MODULE per action via `permission_module_map`.
    That matters when a custom action on one resource semantically belongs to
    another — recording marks lives on the exam-paper viewset but is governed by
    `examinations.mark`, because that is the permission a teacher actually holds.
    """

    message = "You do not have permission to perform this action."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_superuser:
            return True

        drf_action = getattr(view, "action", None)
        module_map = getattr(view, "permission_module_map", {}) or {}
        module = module_map.get(drf_action) or getattr(view, "permission_module", None)
        if module is None:
            # Fail closed. A view that forgets to declare its module is a bug,
            # not an open door.
            return False

        action_map = getattr(view, "permission_action_map", {}) or {}
        action = action_map.get(drf_action) or _METHOD_ACTIONS.get(request.method)
        if action is None:
            return False

        return user.has_module_action(module, action)


class IsSelfOrHasModulePermission(HasModulePermission):
    """Allows a user to act on their own record; otherwise defers to the module check."""

    owner_field = "user"

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_superuser:
            return True
        owner = getattr(obj, getattr(view, "owner_field", self.owner_field), None)
        if owner == user:
            return True
        return self.has_permission(request, view)


class ReadOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS
