"""
One error envelope for the whole API.

The legacy system returned HTTP 200 for everything — including permission denials
and validation failures — and used three different error key names ("error",
"msg", "message") with validation messages pre-rendered as HTML. A client could
not distinguish success from denial. Every error here is a real status code and
one predictable shape.

    {
      "error": {
        "code": "validation_error",
        "message": "Validation failed.",
        "details": {"amount": ["This field is required."]}
      }
    }
"""

import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

_CODE_BY_STATUS = {
    status.HTTP_400_BAD_REQUEST: "validation_error",
    status.HTTP_401_UNAUTHORIZED: "not_authenticated",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_429_TOO_MANY_REQUESTS: "throttled",
}


def build_error(code, message, details=None, status_code=status.HTTP_400_BAD_REQUEST):
    payload = {"error": {"code": code, "message": message}}
    if details:
        payload["error"]["details"] = details
    return Response(payload, status=status_code)


def api_exception_handler(exc, context):
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    response = drf_exception_handler(exc, context)

    if response is None:
        logger.exception("Unhandled API exception", exc_info=exc)
        return build_error(
            "server_error",
            "An unexpected error occurred.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if isinstance(exc, exceptions.ValidationError):
        # DRF's ValidationError.default_code is the unhelpfully generic "invalid".
        code = "validation_error"
    else:
        code = getattr(exc, "default_code", None) or _CODE_BY_STATUS.get(
            response.status_code, "error"
        )
    data = response.data

    if isinstance(data, dict) and "detail" in data:
        message = str(data["detail"])
        details = None
    elif isinstance(data, dict):
        # Field-level validation errors: {"amount": ["required"], ...}
        message = "Validation failed."
        details = {
            field: [str(m) for m in (msgs if isinstance(msgs, list) else [msgs])]
            for field, msgs in data.items()
        }
    elif isinstance(data, list):
        message = "Validation failed."
        details = {"non_field_errors": [str(m) for m in data]}
    else:
        message = str(data)
        details = None

    response.data = {"error": {"code": code, "message": message}}
    if details:
        response.data["error"]["details"] = details
    return response
