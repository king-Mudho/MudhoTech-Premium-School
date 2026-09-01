"""
Recording who signed in, and who was given what.

★ Legacy's `userlog` recorded **only successful logins** — so a run of failed
attempts against an account left no trace, which is the one thing a login log
exists to show. The screen that displayed it, `admin/Userlog.php`, has **no
permission check across its two methods**, and shows every user's email, IP
address and user agent to anybody who can reach the admin area. The `user_log`
permission code exists in the database and is checked by nothing.

The record itself was built to decay: `user varchar(100)` held an email and
`role varchar(100)` a display name, so renaming a role rewrote history; `id
int(11)` had no auto-increment and the sample row carries `id = 0`; and
`login_datetime timestamp ... ON UPDATE current_timestamp()` rewrote itself
whenever the row was touched.

BR-ADM-001  Every sign-in attempt is recorded, including the ones that failed.
BR-ADM-002  A log entry is append-only and never rewrites itself.
BR-ADM-003  Recording an event never breaks the thing being recorded.
"""

from __future__ import annotations

import logging

from apps.accounts.models import AuditAction, AuditEvent, LoginEvent, LoginOutcome

logger = logging.getLogger(__name__)

#: Truncation limits, so a hostile user agent cannot fill the column.
MAX_USER_AGENT = 400
MAX_USERNAME = 150


def client_ip(request):
    """
    The caller's address.

    `X-Forwarded-For` is only trusted when the deployment sits behind a proxy
    that sets it — `USE_X_FORWARDED_FOR` — because a client can send the header
    itself and would otherwise choose what the log says about them.
    """
    from django.conf import settings

    if getattr(settings, "USE_X_FORWARDED_FOR", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def user_agent(request):
    return (request.META.get("HTTP_USER_AGENT") or "")[:MAX_USER_AGENT]


def record_login(*, request, username, outcome, user=None):
    """
    ★ BR-ADM-001/003.

    Swallows its own failures: a login must not fail because the log could not
    be written, and a failed login must not succeed for the same reason.
    """
    try:
        return LoginEvent.objects.create(
            user=user,
            username=(username or "")[:MAX_USERNAME],
            outcome=outcome,
            ip_address=client_ip(request) if request else None,
            user_agent=user_agent(request) if request else "",
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not record a login event: %s", exc)
        return None


def record(*, action, actor=None, target=None, summary, request=None, target_label=""):
    """One security-significant act. Never raises into its caller."""
    try:
        return AuditEvent.objects.create(
            action=action,
            actor=actor if _is_real(actor) else None,
            actor_label=_label(actor),
            target=target if _is_real(target) else None,
            target_label=target_label or _label(target),
            summary=summary[:400],
            ip_address=client_ip(request) if request else None,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not record an audit event: %s", exc)
        return None


def _is_real(user):
    return bool(user is not None and getattr(user, "pk", None))


def _label(user):
    if not _is_real(user):
        return ""
    return (user.full_name or user.get_username())[:150]


# ------------------------------------------------------------------- reading


def login_history(*, user=None, outcome=None, date_from=None, date_to=None):
    queryset = LoginEvent.objects.select_related("user")
    if user is not None:
        queryset = queryset.filter(user=user)
    if outcome:
        queryset = queryset.filter(outcome=outcome)
    if date_from:
        queryset = queryset.filter(occurred_at__date__gte=date_from)
    if date_to:
        queryset = queryset.filter(occurred_at__date__lte=date_to)
    return queryset


def audit_history(*, action=None, actor=None, target=None, date_from=None, date_to=None):
    queryset = AuditEvent.objects.select_related("actor", "target")
    if action:
        queryset = queryset.filter(action=action)
    if actor is not None:
        queryset = queryset.filter(actor=actor)
    if target is not None:
        queryset = queryset.filter(target=target)
    if date_from:
        queryset = queryset.filter(occurred_at__date__gte=date_from)
    if date_to:
        queryset = queryset.filter(occurred_at__date__lte=date_to)
    return queryset


def failed_attempts(*, date_from=None, date_to=None, threshold=3):
    """
    ★ Usernames with repeated failures — the question legacy's log could not be
    asked, because it recorded only the attempts that worked.
    """
    from django.db.models import Count, Max

    rows = (
        login_history(date_from=date_from, date_to=date_to)
        .exclude(outcome=LoginOutcome.SUCCESS)
        .values("username")
        .annotate(failures=Count("id"), last_at=Max("occurred_at"))
        .filter(failures__gte=threshold)
        .order_by("-failures", "username")
    )
    return {
        "threshold": threshold,
        "date_from": date_from,
        "date_to": date_to,
        "rows": [
            {
                "username": row["username"],
                "failures": row["failures"],
                "last_at": row["last_at"],
                #: Whether the username matched a real account at all.
                "known_user": LoginEvent.objects.filter(
                    username=row["username"], user__isnull=False
                ).exists(),
            }
            for row in rows
        ],
        "total": len(rows),
    }
