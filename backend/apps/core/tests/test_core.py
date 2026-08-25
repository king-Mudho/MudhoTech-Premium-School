"""Core primitives: money, error envelope, Celery wiring."""

from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.fields import MONEY_DECIMAL_PLACES, MONEY_MAX_DIGITS, MoneyField


def test_money_field_is_decimal_18_4():
    """
    BR-FIN-001..004 / BR-PAY-001: legacy money was int(11) for payroll, float for
    fees, and varchar for the general ledger. Everything here is NUMERIC(18,4).
    """
    field = MoneyField()
    assert field.max_digits == MONEY_MAX_DIGITS == 18
    assert field.decimal_places == MONEY_DECIMAL_PLACES == 4


def test_money_field_default_is_decimal_not_float():
    field = MoneyField()
    assert isinstance(field.default, Decimal)
    assert not isinstance(field.default, float)


def test_money_field_deconstructs_cleanly_for_migrations():
    name, path, args, kwargs = MoneyField().deconstruct()
    assert "max_digits" not in kwargs
    assert "decimal_places" not in kwargs


@pytest.mark.django_db
def test_health_endpoint_reports_dependencies():
    response = APIClient().get(reverse("v1:core:health"))
    assert response.status_code in (200, 503)
    assert set(response.data["checks"]) == {"database", "redis"}


@pytest.mark.django_db
def test_error_envelope_shape_on_validation_failure():
    """
    One envelope everywhere. MKS used three different key names ("error", "msg",
    "message") and returned validation messages as pre-rendered HTML.
    """
    response = APIClient().post(reverse("v1:accounts:login"), {}, format="json")
    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"
    assert "username" in response.data["error"]["details"]
    # Plain strings, not HTML.
    assert "<p>" not in response.data["error"]["details"]["username"][0]


@pytest.mark.django_db
def test_celery_ping_task_runs():
    """
    Foundation DoD: Celery is wired. Under the testing settings this runs eagerly;
    the worker path is verified separately against the real Redis broker.
    """
    from apps.core.tasks import ping

    result = ping.delay()
    assert result.get(timeout=10)["pong"] is True


# ------------------------------------------------- permission_module_map


@pytest.mark.django_db
def test_permission_module_map_overrides_the_module_per_action(rf):
    """
    A custom action may be governed by a different module than the viewset it
    lives on. Marks entry sits on the exam-paper viewset for URL reasons but is
    governed by `examinations.mark` — the permission a teacher actually holds.
    Without this, teachers could not enter marks at all.
    """
    from django.core.management import call_command

    from apps.accounts.models import Role, User
    from apps.core.permissions import HasModulePermission

    call_command("seed_foundation", verbosity=0)

    teacher = User.objects.create_user(username="tchr-map", password="x")
    teacher.roles.add(Role.objects.get(code="teacher"))

    class PaperViewLikeExaminations:
        action = "record_marks"
        permission_module = "examinations.schedule"   # teacher has view only
        permission_action_map = {"record_marks": "change"}
        permission_module_map = {"record_marks": "examinations.mark"}  # teacher has change

    request = rf.post("/")
    request.user = teacher
    assert HasModulePermission().has_permission(request, PaperViewLikeExaminations()) is True


@pytest.mark.django_db
def test_without_the_map_the_viewset_module_still_applies(rf):
    from django.core.management import call_command

    from apps.accounts.models import Role, User
    from apps.core.permissions import HasModulePermission

    call_command("seed_foundation", verbosity=0)

    teacher = User.objects.create_user(username="tchr-nomap", password="x")
    teacher.roles.add(Role.objects.get(code="teacher"))

    class PaperViewWithoutMap:
        action = "record_marks"
        permission_module = "examinations.schedule"
        permission_action_map = {"record_marks": "change"}

    request = rf.post("/")
    request.user = teacher
    # Teacher holds only `view` on examinations.schedule, so this is refused.
    assert HasModulePermission().has_permission(request, PaperViewWithoutMap()) is False


@pytest.mark.django_db
def test_an_apiview_maps_its_permission_by_http_method(rf):
    """
    ★ A plain `APIView` has no `action` attribute, so both maps are keyed by
    lower-cased HTTP method there instead.

    Every report in this codebase is written as an `APIView`. Before this, a
    declaration of `{"get": "change"}` on one was silently discarded and the
    method default of `view` applied — the Download Center's usage report, which
    says who fetched what, was readable by anybody who could see the module.
    """
    from django.core.management import call_command

    from apps.accounts.models import Role, User
    from apps.core.permissions import HasModulePermission

    call_command("seed_foundation", verbosity=0)

    teacher = User.objects.create_user(username="tchr-apiview", password="x")
    teacher.roles.add(Role.objects.get(code="teacher"))

    class ScheduleReportLikeAnAPIView:
        """No `action` attribute — this is what `APIView` looks like."""

        permission_module = "examinations.schedule"   # teacher holds view only
        permission_action_map = {"get": "change"}

    request = rf.get("/")
    request.user = teacher
    assert (
        HasModulePermission().has_permission(request, ScheduleReportLikeAnAPIView())
        is False
    )


@pytest.mark.django_db
def test_an_apiview_may_also_remap_its_module_by_http_method(rf):
    from django.core.management import call_command

    from apps.accounts.models import Role, User
    from apps.core.permissions import HasModulePermission

    call_command("seed_foundation", verbosity=0)

    teacher = User.objects.create_user(username="tchr-apiview-mod", password="x")
    teacher.roles.add(Role.objects.get(code="teacher"))

    class ReportLikeAnAPIView:
        permission_module = "examinations.schedule"
        permission_action_map = {"get": "change"}
        permission_module_map = {"get": "examinations.mark"}  # teacher has change

    request = rf.get("/")
    request.user = teacher
    assert HasModulePermission().has_permission(request, ReportLikeAnAPIView()) is True


@pytest.mark.django_db
def test_a_viewset_action_still_wins_over_the_method_key(rf):
    """The action name is the more specific key, so it is tried first."""
    from django.core.management import call_command

    from apps.accounts.models import Role, User
    from apps.core.permissions import HasModulePermission

    call_command("seed_foundation", verbosity=0)

    teacher = User.objects.create_user(username="tchr-precedence", password="x")
    teacher.roles.add(Role.objects.get(code="teacher"))

    class BothKeys:
        action = "summary"
        permission_module = "examinations.schedule"
        permission_action_map = {"summary": "view", "get": "change"}

    request = rf.get("/")
    request.user = teacher
    assert HasModulePermission().has_permission(request, BothKeys()) is True
