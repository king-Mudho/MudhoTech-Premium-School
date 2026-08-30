"""
The two ways a message leaves the school.

★ BR-MSG-008. Legacy kept the SMTP password and every SMS gateway API token in
the database in plain text — `emailconfig.smtp_password`, `smsconfig.password` —
and `Emailconfig::index()` rendered the stored password back into an HTML input
on the settings page. `Smsconfig.php` then carried **1 permission check across
8 methods**: `index()` was gated, and the six methods that *write* the
credentials — `twilio()`, `clickatell()`, `custom()`, `msgnineone()`,
`smscountry()`, `textlocal()` — had none at all.

Here credentials come from the environment and are never stored, never
serialised and never returned. `ChannelSettings` holds only operating choices.

Every send returns a `Result` rather than raising, because a campaign must
record what happened to each recipient — legacy discarded the return value of
`send_mail()` and `sendSMS()` and then reported success unconditionally.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Result:
    ok: bool
    error: str = ""


def _truncate(text, limit=300):
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ------------------------------------------------------------------- email


def email_is_configured() -> bool:
    """
    Whether mail can actually go out.

    The console and in-memory backends are configured for the purposes of this
    check — they just do not leave the machine.
    """
    backend = getattr(settings, "EMAIL_BACKEND", "")
    if "smtp" not in backend:
        return True
    return bool(getattr(settings, "EMAIL_HOST", ""))


def send_email(*, to, subject, body, from_name="", connection=None) -> Result:
    if not to:
        return Result(False, "No email address.")
    if not email_is_configured():
        return Result(False, "Email is not configured.")

    from_email = settings.DEFAULT_FROM_EMAIL
    if from_name:
        from_email = f"{from_name} <{from_email}>"

    try:
        message = EmailMultiAlternatives(
            subject=subject,
            body=strip_html(body),
            from_email=from_email,
            to=[to],
            connection=connection,
        )
        message.attach_alternative(body, "text/html")
        sent = message.send()
    except Exception as exc:  # noqa: BLE001 — the outcome is the record
        logger.warning("Email to %s failed: %s", to, exc)
        return Result(False, _truncate(exc))

    if not sent:
        return Result(False, "The mail server accepted nothing.")
    return Result(True)


def open_email_connection():
    """One SMTP connection for a whole campaign, not one per recipient."""
    return get_connection(fail_silently=False)


def strip_html(html: str) -> str:
    """A plain-text alternative. Legacy sent HTML as the SMS body via strip_tags."""
    from django.utils.html import strip_tags

    return strip_tags(html).strip()


# --------------------------------------------------------------------- SMS


class SmsError(Exception):
    pass


def send_sms(*, to, body, settings_row) -> Result:
    """
    Hand one message to the configured gateway.

    `disabled` is not an error condition to hide — a campaign that asked for SMS
    while SMS is off records every recipient as failed with that reason, which
    is exactly what an operator needs to see.
    """
    from apps.messaging.models import SmsProvider

    if not to:
        return Result(False, "No mobile number.")

    provider = settings_row.sms_provider
    if not settings_row.sms_enabled or provider == SmsProvider.DISABLED:
        return Result(False, "SMS is switched off.")

    text = strip_html(body)

    if provider == SmsProvider.CONSOLE:
        logger.info("SMS to %s: %s", to, text)
        return Result(True)

    if provider == SmsProvider.TWILIO:
        return _send_twilio(to=to, text=text, settings_row=settings_row)

    if provider == SmsProvider.HTTP:
        return _send_http(to=to, text=text, settings_row=settings_row)

    return Result(False, f"Unknown SMS provider '{provider}'.")


def _credentials(*names):
    """Read gateway credentials from the environment. Never from the database."""
    import os

    return {name: os.environ.get(name, "") for name in names}


def _post(url, *, data, auth=None, timeout=15):
    import requests

    return requests.post(url, data=data, auth=auth, timeout=timeout)


def _send_twilio(*, to, text, settings_row) -> Result:
    creds = _credentials("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN")
    sid = creds["TWILIO_ACCOUNT_SID"]
    token = creds["TWILIO_AUTH_TOKEN"]
    sender = settings_row.sms_sender_id

    if not (sid and token):
        return Result(
            False, "TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN are not set."
        )
    if not sender:
        return Result(False, "No sender id is configured.")

    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    try:
        response = _post(
            url, data={"To": to, "From": sender, "Body": text}, auth=(sid, token)
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("SMS to %s failed: %s", to, exc)
        return Result(False, _truncate(exc))

    if response.status_code >= 400:
        return Result(False, _truncate(f"{response.status_code}: {response.text}"))
    return Result(True)


def _send_http(*, to, text, settings_row) -> Result:
    """
    A gateway that takes a form-encoded POST — the shape legacy called
    "custom", and the shape most regional African SMS gateways use.
    """
    creds = _credentials("SMS_HTTP_URL", "SMS_HTTP_API_KEY")
    url = creds["SMS_HTTP_URL"]
    if not url:
        return Result(False, "SMS_HTTP_URL is not set.")

    payload = {"to": to, "message": text}
    if settings_row.sms_sender_id:
        payload["from"] = settings_row.sms_sender_id
    if creds["SMS_HTTP_API_KEY"]:
        payload["api_key"] = creds["SMS_HTTP_API_KEY"]

    try:
        response = _post(url, data=payload)
    except Exception as exc:  # noqa: BLE001
        logger.warning("SMS to %s failed: %s", to, exc)
        return Result(False, _truncate(exc))

    if response.status_code >= 400:
        return Result(False, _truncate(f"{response.status_code}: {response.text}"))
    return Result(True)
