from django.conf import settings
from django.db import connection
from drf_spectacular.utils import extend_schema
from redis import Redis
from redis.exceptions import RedisError
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Liveness + dependency check for Postgres and Redis."""

    permission_classes = [AllowAny]

    @extend_schema(
        summary="Service health",
        responses={200: dict, 503: dict},
        auth=[],
    )
    def get(self, request):
        checks = {"database": "unknown", "redis": "unknown"}

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks["database"] = "ok"
        except Exception:  # noqa: BLE001 - health check reports, never raises
            checks["database"] = "error"

        try:
            Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2).ping()
            checks["redis"] = "ok"
        except (RedisError, OSError):
            checks["redis"] = "error"

        healthy = all(v == "ok" for v in checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )
