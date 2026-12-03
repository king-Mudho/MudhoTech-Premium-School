"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_leave_type_rejects_negative_default_entitlement(hr_client):
    response = hr_client.post(reverse("v1:payroll:leave-type-list"), {
        "code": "BAD", "name": "Invalid leave", "is_paid": True,
        "default_days_per_year": "-1.00",
    }, format="json")
    assert response.status_code == 400


def test_leave_allocation_rejects_negative_entitlement(hr_client, teacher, annual_leave):
    response = hr_client.post(reverse("v1:payroll:leave-allocation-list"), {
        "staff": teacher.pk, "leave_type": annual_leave.pk, "year": 2026, "days": "-2.00",
    }, format="json")
    assert response.status_code == 400


def test_teacher_cannot_change_individual_leave_entitlements(teacher_client, teacher, annual_leave):
    response = teacher_client.post(reverse("v1:payroll:leave-allocation-list"), {
        "staff": teacher.pk, "leave_type": annual_leave.pk, "year": 2026, "days": "20.00",
    }, format="json")
    assert response.status_code == 403


@pytest.mark.parametrize("year", [0, 10000, "not-a-year"])
def test_leave_allocation_rejects_invalid_year(hr_client, teacher, annual_leave, year):
    response = hr_client.post(reverse("v1:payroll:leave-allocation-list"), {
        "staff": teacher.pk, "leave_type": annual_leave.pk, "year": year, "days": "2.00",
    }, format="json")
    assert response.status_code == 400


def test_allocation_cannot_be_created_or_reduced_below_approved_leave(hr_client, teacher, annual_leave):
    from apps.payroll.models import LeaveAllocation
    from apps.payroll.services import leave_service

    request = leave_service.request_leave(staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13))
    leave_service.decide(leave_request=request, approve=True)
    url = reverse("v1:payroll:leave-allocation-list")
    payload = {"staff": teacher.pk, "leave_type": annual_leave.pk, "year": 2026, "days": "4.00"}
    assert hr_client.post(url, payload, format="json").status_code == 400
    assert not LeaveAllocation.objects.filter(staff=teacher).exists()
    payload["days"] = "8.00"
    created = hr_client.post(url, payload, format="json")
    assert created.status_code == 201
    detail = reverse("v1:payroll:leave-allocation-detail", args=[created.data["id"]])
    assert hr_client.patch(detail, {"days": "4.00"}, format="json").status_code == 400
    assert hr_client.patch(detail, {"year": 2027}, format="json").status_code == 400
    assert hr_client.patch(detail, {"days": "6.00"}, format="json").status_code == 200


def test_allocation_cannot_be_removed_if_default_is_below_approved_leave(hr_client, teacher, annual_leave):
    from apps.payroll.models import LeaveAllocation
    from apps.payroll.services import leave_service

    allocation = LeaveAllocation.objects.create(staff=teacher, leave_type=annual_leave, year=2026, days=Decimal("10"))
    request = leave_service.request_leave(staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13))
    leave_service.decide(leave_request=request, approve=True)
    annual_leave.default_days_per_year = Decimal("3")
    annual_leave.save(update_fields=["default_days_per_year"])
    detail = reverse("v1:payroll:leave-allocation-detail", args=[allocation.pk])
    assert hr_client.delete(detail).status_code == 400
    assert LeaveAllocation.objects.filter(pk=allocation.pk).exists()


def test_default_entitlement_cannot_be_reduced_below_unallocated_approved_leave(hr_client, teacher, annual_leave):
    from apps.payroll.models import LeaveAllocation
    from apps.payroll.services import leave_service

    request = leave_service.request_leave(staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13))
    leave_service.decide(leave_request=request, approve=True)
    detail = reverse("v1:payroll:leave-type-detail", args=[annual_leave.pk])
    assert hr_client.patch(detail, {"default_days_per_year": "4.00"}, format="json").status_code == 400
    LeaveAllocation.objects.create(staff=teacher, leave_type=annual_leave, year=2026, days=Decimal("8"))
    assert hr_client.patch(detail, {"default_days_per_year": "4.00"}, format="json").status_code == 200


def test_leave_search_finds_employee_by_name_and_number(hr_client, teacher, annual_leave):
    from apps.payroll.services import leave_service

    request = leave_service.request_leave(staff=teacher, leave_type=annual_leave, start_date=date(2026, 3, 9), end_date=date(2026, 3, 10))
    for term in (teacher.user.first_name, teacher.employee_id):
        response = hr_client.get(reverse("v1:payroll:leave-request-list"), {"search": term})
        assert response.status_code == 200
        assert [row["id"] for row in response.data["results"]] == [request.pk]


# ---------------------------------------------------------------- ★ payslips


def test_a_payslip_cannot_be_created_through_the_api(admin_client, teacher, structure, run):
    """
    ★ **The defect this module exists to fix.** Legacy's payslip endpoint
    accepted `net_salary` from the request and stored it. There is deliberately
    no create route here at all.
    """
    r = admin_client.post(
        reverse("v1:payroll:payslip-list"),
        {"run": run.pk, "staff": teacher.pk, "net_salary": "999999"},
        format="json",
    )
    # 405, not 403: even a user with every payroll permission cannot post one,
    # because the route does not exist.
    assert r.status_code == 405


def test_a_payslip_cannot_be_edited_through_the_api(admin_client, teacher, structure, run):
    from apps.payroll.services import payroll_service

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    r = admin_client.patch(
        reverse("v1:payroll:payslip-detail", args=[payslip.pk]),
        {"net_pay": "999999"},
        format="json",
    )
    assert r.status_code == 405


def test_generate_computes_every_figure(hr_client, teacher, structure, run):
    r = hr_client.post(
        reverse("v1:payroll:run-generate", args=[run.pk]),
        {"staff": [teacher.pk]},
        format="json",
    )
    assert r.status_code == 200
    assert len(r.data["generated"]) == 1

    listing = hr_client.get(reverse("v1:payroll:payslip-list"))
    payslip = listing.data["results"][0]
    assert payslip["net_pay"] == "1040.0000"
    assert isinstance(payslip["net_pay"], str), "API_CONVENTIONS §8"


def test_generate_reports_who_was_skipped(hr_client, teacher, clerk, structure, run):
    r = hr_client.post(
        reverse("v1:payroll:run-generate", args=[run.pk]), {}, format="json"
    )
    assert len(r.data["generated"]) == 1
    assert r.data["skipped"][0]["reason"] == "no_salary_structure"


def test_payslip_detail(hr_client, teacher, structure, run):
    from apps.payroll.services import payroll_service

    payslip = payroll_service.generate_payslip(run=run, staff=teacher)
    r = hr_client.get(reverse("v1:payroll:payslip-detail-view", args=[payslip.pk]))
    assert r.status_code == 200
    assert r.data["net_pay"] == "1040.0000"
    assert len(r.data["earnings"]) == 2
    assert len(r.data["deductions"]) == 1


# -------------------------------------------------------------------- runs


def test_create_a_run(hr_client, chart, period):
    r = hr_client.post(
        reverse("v1:payroll:run-list"),
        {"period_start": "2026-04-01", "period_end": "2026-04-30"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["name"] == "April 2026"


def test_a_duplicate_period_is_a_409(hr_client, run):
    r = hr_client.post(
        reverse("v1:payroll:run-list"),
        {"period_start": "2026-03-01", "period_end": "2026-03-31"},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "run_exists"


def test_approve_and_pay_a_run(accountant_client, teacher, structure, run, chart, period):
    from apps.payroll.services import payroll_service

    payroll_service.generate_payslip(run=run, staff=teacher)

    approved = accountant_client.post(reverse("v1:payroll:run-approve", args=[run.pk]))
    assert approved.status_code == 200
    assert approved.data["status"] == "approved"
    assert approved.data["journal_entry_number"] is not None

    paid = accountant_client.post(
        reverse("v1:payroll:run-pay", args=[run.pk]),
        {"paid_on": "2026-03-31"},
        format="json",
    )
    assert paid.status_code == 200 and paid.data["status"] == "paid"


def test_paying_before_approval_is_a_409(accountant_client, teacher, structure, run, chart, period):
    from apps.payroll.services import payroll_service

    payroll_service.generate_payslip(run=run, staff=teacher)
    r = accountant_client.post(reverse("v1:payroll:run-pay", args=[run.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "run_not_approved"


def test_an_empty_run_cannot_be_approved(accountant_client, run, chart, period):
    r = accountant_client.post(reverse("v1:payroll:run-approve", args=[run.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "run_is_empty"


# ------------------------------------------------------------------ register


def test_the_payroll_register(hr_client, teacher, structure, run):
    from apps.payroll.services import payroll_service

    payroll_service.generate_payslip(run=run, staff=teacher)
    r = hr_client.get(reverse("v1:payroll:register"), {"run": run.pk})
    assert r.status_code == 200
    assert r.data["totals"]["net_pay"] == "1040.0000"


def test_the_register_requires_a_run(hr_client, chart, period):
    r = hr_client.get(reverse("v1:payroll:register"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "run_required"


def test_register_csv_export(hr_client, teacher, structure, run):
    from apps.payroll.services import payroll_service

    payroll_service.generate_payslip(run=run, staff=teacher)
    r = hr_client.get(reverse("v1:payroll:register"), {"run": run.pk, "export": "csv"})
    assert r.status_code == 200 and r["Content-Type"] == "text/csv"
    assert "TOTAL" in r.content.decode()


# --------------------------------------------------------------------- leave


def test_request_leave_through_the_api(hr_client, teacher, annual_leave):
    r = hr_client.post(
        reverse("v1:payroll:leave-request-list"),
        {
            "staff": teacher.pk,
            "leave_type": annual_leave.pk,
            "start_date": "2026-03-09",
            "end_date": "2026-03-13",
        },
        format="json",
    )
    assert r.status_code == 201
    assert r.data["days"] == "5.00"
    assert r.data["status"] == "pending"


def test_exceeding_the_entitlement_is_a_409(hr_client, teacher, annual_leave):
    r = hr_client.post(
        reverse("v1:payroll:leave-request-list"),
        {
            "staff": teacher.pk,
            "leave_type": annual_leave.pk,
            "start_date": "2026-03-02",
            "end_date": "2026-05-29",
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "exceeds_entitlement"


def test_decide_a_leave_request(admin_client, teacher, annual_leave):
    from apps.payroll.services import leave_service

    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    r = admin_client.post(
        reverse("v1:payroll:leave-request-decide", args=[request.pk]),
        {"approve": True, "note": "Approved"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["status"] == "approved"
    assert r.data["decided_by_name"] is not None


def test_deciding_twice_is_a_409(admin_client, teacher, annual_leave):
    from apps.payroll.services import leave_service

    request = leave_service.request_leave(
        staff=teacher, leave_type=annual_leave,
        start_date=date(2026, 3, 9), end_date=date(2026, 3, 13),
    )
    leave_service.decide(leave_request=request, approve=True)
    r = admin_client.post(
        reverse("v1:payroll:leave-request-decide", args=[request.pk]),
        {"approve": False},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "already_decided"


def test_leave_balances(hr_client, teacher, annual_leave, unpaid_leave):
    r = hr_client.get(
        reverse("v1:payroll:leave-request-balances"),
        {"staff": teacher.pk, "year": 2026},
    )
    assert r.status_code == 200
    assert {row["leave_type"] for row in r.data["results"]} == {"ANN", "UNP"}
    assert r.data["results"][0]["remaining"] == "22.00"


def test_balances_require_a_staff_member(hr_client, chart, period):
    r = hr_client.get(reverse("v1:payroll:leave-request-balances"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "staff_required"


@pytest.mark.parametrize("params", [
    {"staff": "bad", "year": "2026"}, {"staff": "99999999999999999999999999"},
    {"staff": "1", "year": "not-a-year"}, {"staff": "1", "year": "10000"},
])
def test_leave_balance_invalid_parameters_do_not_crash(hr_client, teacher, params):
    params = dict(params)
    if params["staff"] == "1":
        params["staff"] = str(teacher.pk)
    assert hr_client.get(reverse("v1:payroll:leave-request-balances"), params).status_code == 400


# --------------------------------------------------------------- permissions


def test_a_teacher_sees_no_payroll(teacher_client, teacher, structure, run):
    """
    MKS had **three commented-out permission checks** in this area —
    `Payroll::create()`, `Leaverequest::leaveRecord()` and
    `Leaverequest::addLeave()` — so generating payroll was unauthorised.
    """
    for name in ["run-list", "payslip-list", "component-list", "structure-list"]:
        assert teacher_client.get(reverse(f"v1:payroll:{name}")).status_code == 403
    assert teacher_client.get(reverse("v1:payroll:register")).status_code == 403


def test_hr_can_generate_but_not_approve(hr_client, teacher, structure, run, chart, period):
    """
    Approving payroll posts money to the ledger, so it is an `approve` action —
    a different act from preparing it.
    """
    assert hr_client.post(
        reverse("v1:payroll:run-generate", args=[run.pk]), {}, format="json"
    ).status_code == 200
    assert hr_client.post(
        reverse("v1:payroll:run-approve", args=[run.pk])
    ).status_code == 403


def test_the_accountant_authorises_what_hr_prepared(
    hr_client, accountant_client, teacher, structure, run, chart, period
):
    """The other half of the separation, exercised end to end."""
    hr_client.post(reverse("v1:payroll:run-generate", args=[run.pk]), {}, format="json")
    assert accountant_client.post(
        reverse("v1:payroll:run-approve", args=[run.pk])
    ).status_code == 200
