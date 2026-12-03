"""Optional end-to-end SMTP test against an explicitly supplied local Mailpit."""
import os
import re

import pytest
import requests
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User


@pytest.mark.django_db
def test_synthetic_password_reset_through_local_smtp(settings):
    smtp_port = os.environ.get("MUDHOTECH_TEST_MAILPIT_SMTP_PORT")
    http_port = os.environ.get("MUDHOTECH_TEST_MAILPIT_HTTP_PORT")
    if not smtp_port or not http_port:
        pytest.skip("An isolated local Mailpit instance was not explicitly configured")
    if not all(port.isdigit() and 1 <= int(port) <= 65535 for port in (smtp_port, http_port)):
        pytest.fail("Invalid local Mailpit test ports")
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST = "127.0.0.1"
    settings.EMAIL_PORT = int(smtp_port)
    settings.EMAIL_HOST_USER = ""
    settings.EMAIL_HOST_PASSWORD = ""
    settings.EMAIL_USE_TLS = False
    settings.EMAIL_USE_SSL = False
    settings.EMAIL_TIMEOUT = 5
    settings.DEFAULT_FROM_EMAIL = "school@example.invalid"
    user = User.objects.create_user(username="synthetic_reset_smtp", email="learner@example.invalid", password="Original-Test-Pass-82")
    client = APIClient()
    response = client.post(reverse("v1:accounts:password-reset"), {"username_or_email": user.username}, format="json")
    assert response.status_code == 202
    with requests.Session() as session:
        # Do not send the synthetic token through a workstation HTTP proxy.
        session.trust_env = False
        message = session.get(f"http://127.0.0.1:{http_port}/view/latest.txt", timeout=5)
    assert message.status_code == 200
    token = next((line for line in message.text.splitlines() if re.fullmatch(r"[A-Za-z0-9_-]{64}", line)), None)
    assert token is not None
    reset = client.post(reverse("v1:accounts:password-reset-confirm"), {"token": token, "new_password": "Updated-Test-Pass-93"}, format="json")
    assert reset.status_code == 204
    assert client.post(reverse("v1:accounts:password-reset-confirm"), {"token": token, "new_password": "Updated-Test-Pass-94"}, format="json").status_code == 400
    login = client.post(reverse("v1:accounts:login"), {"username": user.username, "password": "Updated-Test-Pass-93"}, format="json")
    assert login.status_code == 200
