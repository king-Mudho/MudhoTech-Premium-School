"""
Routes, buses and riders.

Legacy kept the rider on the learner (`students.vehroute_id`, `0` when blank),
pinned them to a *bus* rather than a route, and billed the fare through a
parallel fee table with three `float(10,2)` money columns.

BR-TRN-001  A learner rides at most one route at a time.
BR-TRN-002  Ending a ride records a date; it does not delete the allocation.
BR-TRN-003  The fare is copied when the learner joins.
BR-TRN-004  A learner rides a route; a bus is assigned to the route separately.
BR-TRN-005  A term's fare is charged onto the learner's fee invoice, once.
BR-TRN-006  The transport roll is a permissioned report, narrowed for a teacher.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.core.fields import ZERO
from apps.transport.models import (
    Route,
    TransportAllocation,
    TransportCharge,
    VehicleAssignment,
)

QUANTUM = Decimal("0.0001")

#: Where a fare's income goes, so it is not buried in tuition.
TRANSPORT_INCOME = "4400"
#: The fee type a transport charge is raised under, created on first use.
TRANSPORT_FEE_TYPE = "Transport"


class TransportError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def current_allocations(*, route=None, as_of=None):
    """
    Who is riding right now — or was, on a given date.

    Derived from the dates. There is no rider counter to drift, and no flag.
    """
    queryset = TransportAllocation.objects.filter(ended_on__isnull=True)
    if as_of is not None:
        queryset = TransportAllocation.objects.filter(started_on__lte=as_of).filter(
            Q(ended_on__isnull=True) | Q(ended_on__gt=as_of)
        )
    if route is not None:
        queryset = queryset.filter(route=route)
    return queryset


def current_vehicles(*, route, as_of=None):
    """
    The buses serving a route.

    ★ This is what `transport_route.no_of_vehicle` was pretending to be — an
    `int` written on create and edit, never reconciled against `vehicle_routes`,
    and displayed only in the two controllers with no permission checks.
    """
    queryset = VehicleAssignment.objects.filter(route=route, effective_to__isnull=True)
    if as_of is not None:
        queryset = VehicleAssignment.objects.filter(
            route=route, effective_from__lte=as_of
        ).filter(Q(effective_to__isnull=True) | Q(effective_to__gt=as_of))
    return queryset.select_related("vehicle")


# ------------------------------------------------------------------- routes


@transaction.atomic
def assign_vehicle(*, route, vehicle, effective_from=None, note="", user=None):
    """
    Put a bus on a route.

    Legacy's `vehicle_routes` had no end date, so taking a bus off a route meant
    deleting the row — which erased that it had ever served it. And
    `admin/Vehroute.php` has one permission check across four methods: `edit()`
    and `delete()` have none.
    """
    effective_from = effective_from or timezone.localdate()

    if not route.is_active:
        raise TransportError("route_inactive", f"{route.title} is not running.")

    already = VehicleAssignment.objects.filter(
        route=route, vehicle=vehicle, effective_to__isnull=True
    ).exists()
    if already:
        raise TransportError(
            "vehicle_already_on_route",
            f"{vehicle.registration} already serves {route.title}.",
        )

    return VehicleAssignment.objects.create(
        route=route,
        vehicle=vehicle,
        effective_from=effective_from,
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def release_vehicle(*, assignment, effective_to=None, user=None):
    """Take a bus off a route, keeping the fact that it served it."""
    if assignment.effective_to is not None:
        raise TransportError(
            "already_released",
            f"That bus came off the route on {assignment.effective_to}.",
        )

    effective_to = effective_to or timezone.localdate()
    if effective_to < assignment.effective_from:
        raise TransportError(
            "released_before_assigned",
            f"The bus joined on {assignment.effective_from}; it cannot come off "
            f"on {effective_to}.",
        )

    assignment.effective_to = effective_to
    assignment.updated_by = user
    assignment.save(update_fields=["effective_to", "updated_by", "updated_at"])
    return assignment


# --------------------------------------------------------------- allocation


@transaction.atomic
def allocate(
    *, learner, route, academic_year, started_on=None, pickup_point="", fare=None,
    note="", user=None,
) -> TransportAllocation:
    """
    Put a learner on a route.

    ★ BR-TRN-003 — the fare is copied now. Legacy read `transport_route.fare`
    whenever it rendered the roll, so raising a fare silently restated what
    every existing rider was shown as owing.
    """
    started_on = started_on or timezone.localdate()

    if not route.is_active:
        raise TransportError("route_inactive", f"{route.title} is not running.")

    # BR-TRN-001 — one route at a time.
    existing = (
        TransportAllocation.objects.filter(learner=learner, ended_on__isnull=True)
        .select_related("route")
        .first()
    )
    if existing is not None:
        raise TransportError(
            "learner_already_riding",
            f"{learner.full_name} already rides {existing.route.title}. "
            "Move them rather than adding a second route.",
        )

    return TransportAllocation.objects.create(
        learner=learner,
        route=route,
        academic_year=academic_year,
        fare=_q(fare if fare is not None else route.fare),
        pickup_point=pickup_point,
        started_on=started_on,
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def end_ride(*, allocation, ended_on=None, reason="", user=None):
    """
    BR-TRN-002. The learner stops riding; the record stays.

    Legacy overwrote `students.vehroute_id`, so having left a route and never
    having ridden one looked identical — both were `0`.
    """
    if allocation.ended_on is not None:
        raise TransportError(
            "already_ended", f"That ride ended on {allocation.ended_on}."
        )

    ended_on = ended_on or timezone.localdate()
    if ended_on < allocation.started_on:
        raise TransportError(
            "ended_before_started",
            f"The ride started on {allocation.started_on}; it cannot end on "
            f"{ended_on}.",
        )

    allocation.ended_on = ended_on
    allocation.end_reason = reason
    allocation.updated_by = user
    allocation.save(
        update_fields=["ended_on", "end_reason", "updated_by", "updated_at"]
    )
    return allocation


@transaction.atomic
def change_route(
    *, learner, to_route, moved_on=None, reason="", pickup_point="", user=None
):
    """Move a learner between routes in one transaction, keeping the old ride."""
    moved_on = moved_on or timezone.localdate()

    current = (
        TransportAllocation.objects.filter(learner=learner, ended_on__isnull=True)
        .select_related("route", "academic_year")
        .first()
    )
    if current is None:
        raise TransportError(
            "learner_not_riding",
            f"{learner.full_name} is not on a route. Allocate one instead.",
        )
    if current.route_id == to_route.pk:
        raise TransportError(
            "same_route", f"{learner.full_name} already rides {to_route.title}."
        )

    academic_year = current.academic_year
    end_ride(
        allocation=current,
        ended_on=moved_on,
        reason=reason or f"Moved to {to_route.title}",
        user=user,
    )
    return allocate(
        learner=learner,
        route=to_route,
        academic_year=academic_year,
        started_on=moved_on,
        pickup_point=pickup_point,
        user=user,
    )


# ------------------------------------------------------------------ charging


def transport_fee_type():
    """The fee type a fare is raised under, created on first use."""
    from apps.billing.models import FeeType

    fee_type, _ = FeeType.objects.get_or_create(
        name=TRANSPORT_FEE_TYPE,
        defaults={
            "code": "TRANSPORT",
            "description": "Termly transport fare, raised from a route allocation.",
        },
    )
    return fee_type


@transaction.atomic
def charge_term(*, allocation, term, amount=None, user=None) -> TransportCharge:
    """
    ★ BR-TRN-005. Raise a term's fare onto the learner's fee invoice.

    Legacy billed transport through `student_transport_fees` — a **parallel fee
    table** with `amount`, `amount_discount` and `amount_fine` all `float(10,2)`
    and `date` a `varchar(50)` — that the fee ledger knew nothing about. A
    learner therefore had two balances and neither was complete.

    The fare becomes a line on the invoice the learner already has for that
    term. If they have no invoice, that is refused rather than invented: raising
    fees is Billing's job, not Transport's.
    """
    from apps.billing.models import Invoice, InvoiceStatus
    from apps.billing.services import invoicing_service
    from apps.billing.services.invoicing_service import BillingError

    amount = _q(amount if amount is not None else allocation.fare)
    if amount <= ZERO:
        raise TransportError(
            "fare_not_positive",
            f"{allocation.route.title} has no fare to charge.",
        )

    if TransportCharge.objects.filter(allocation=allocation, term=term).exists():
        raise TransportError(
            "already_charged",
            f"{allocation.learner.full_name} has already been charged for "
            f"{term} on this route.",
        )

    invoice = (
        Invoice.objects.filter(
            enrolment__learner=allocation.learner,
            term=term,
        )
        .exclude(status=InvoiceStatus.CANCELLED)
        .order_by("-id")
        .first()
    )
    if invoice is None:
        raise TransportError(
            "no_invoice",
            f"{allocation.learner.full_name} has no invoice for {term}. "
            "Raise their fees first, then charge the fare onto it.",
        )

    try:
        line = invoicing_service.add_charge(
            invoice=invoice,
            fee_type=transport_fee_type(),
            amount=amount,
            description=f"Transport — {allocation.route.title}",
            income_code=TRANSPORT_INCOME,
            user=user,
        )
    except BillingError as exc:
        raise TransportError(exc.code, exc.message) from exc

    return TransportCharge.objects.create(
        allocation=allocation,
        term=term,
        invoice_line=line,
        amount=amount,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def charge_route(*, route, term, user=None):
    """
    Charge every current rider on a route for a term.

    Reports what it could not do rather than stopping at the first refusal — a
    learner with no invoice yet should not block the other forty.
    """
    charged = []
    skipped = []
    for allocation in current_allocations(route=route).select_related(
        "learner", "route"
    ):
        try:
            charged.append(charge_term(allocation=allocation, term=term, user=user))
        except TransportError as exc:
            skipped.append(
                {
                    "learner": allocation.learner.full_name,
                    "code": exc.code,
                    "reason": exc.message,
                }
            )
    return {"charged": len(charged), "skipped": skipped}


# ------------------------------------------------------------------- reports


def transport_roll(*, route=None, class_section=None, as_of=None, class_ids=None):
    """
    ★ Who rides — the report this module exists to put behind a permission.

    `admin/Route.php::studenttransportdetails()` and `::printTransportReport()`
    are the only two methods in that controller without a `hasPrivilege` call.
    They are `admin/Hostelroom.php`'s pair copy-pasted — the first still says
    `$data['title'] = 'Student Hostel Details';` — and they carried the
    commented-out class-teacher narrowing across with them, while selecting both
    parents' names and phone numbers, the learner's mobile, and the driver's
    contact.

    `class_ids` is that narrowing, restored and actually applied.
    """
    allocations = (
        current_allocations(route=route, as_of=as_of)
        .select_related("route", "learner", "academic_year")
        .order_by("route__code", "learner__last_name", "learner__first_name")
    )
    if class_ids is not None:
        allocations = allocations.filter(
            learner__enrolments__class_section_id__in=class_ids
        ).distinct()
    if class_section is not None:
        allocations = allocations.filter(
            learner__enrolments__class_section=class_section
        ).distinct()

    rows = []
    total_fare = ZERO
    for allocation in allocations:
        learner = allocation.learner
        buses = current_vehicles(route=allocation.route, as_of=as_of)
        rows.append(
            {
                "allocation": allocation.pk,
                "learner": learner.pk,
                "admission_no": learner.admission_no,
                "name": learner.full_name,
                "route": allocation.route.title,
                "pickup_point": allocation.pickup_point,
                "started_on": allocation.started_on,
                "fare": allocation.fare,
                "vehicles": ", ".join(
                    assignment.vehicle.registration for assignment in buses
                ),
            }
        )
        total_fare += allocation.fare

    return {
        "as_of": as_of,
        "rows": rows,
        "total_riders": len(rows),
        "total_fare": total_fare,
    }


def route_summary(*, as_of=None):
    """
    One line per route — riders, buses and the fare income it represents.

    `no_of_vehicle` was an `int` on the route that nothing maintained; here the
    bus count is counted.
    """
    rows = []
    total_riders = 0
    total_fare = ZERO
    for route in Route.objects.filter(is_active=True):
        riders = current_allocations(route=route, as_of=as_of)
        rider_count = riders.count()
        fare_total = riders.aggregate(t=Sum("fare"))["t"] or ZERO
        rows.append(
            {
                "route": route.pk,
                "code": route.code,
                "title": route.title,
                "fare": route.fare,
                "distance_km": route.distance_km,
                "riders": rider_count,
                "vehicles": current_vehicles(route=route, as_of=as_of).count(),
                "fare_total": fare_total,
            }
        )
        total_riders += rider_count
        total_fare += fare_total

    return {
        "as_of": as_of,
        "rows": rows,
        "total_riders": total_riders,
        "total_fare": total_fare,
    }


def learner_history(*, learner):
    """
    Every route a learner has ridden.

    ★ Impossible in legacy: `students.vehroute_id` held one value and was
    overwritten each time it changed.
    """
    allocations = (
        TransportAllocation.objects.filter(learner=learner)
        .select_related("route", "academic_year")
        .prefetch_related("charges__term")
        .order_by("started_on", "id")
    )
    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "rows": [
            {
                "allocation": allocation.pk,
                "route": allocation.route.title,
                "academic_year": allocation.academic_year.name,
                "pickup_point": allocation.pickup_point,
                "started_on": allocation.started_on,
                "ended_on": allocation.ended_on,
                "end_reason": allocation.end_reason,
                "fare": allocation.fare,
                "is_current": allocation.is_current,
                "terms_charged": [
                    charge.term.name for charge in allocation.charges.all()
                ],
            }
            for allocation in allocations
        ],
    }


def uncharged_riders(*, term):
    """
    Current riders with no charge raised for a term.

    Legacy had no way to ask this: transport fees lived in their own table and
    nothing reconciled them against who was actually on a bus.
    """
    charged = TransportCharge.objects.filter(term=term).values_list(
        "allocation_id", flat=True
    )
    allocations = (
        current_allocations()
        .exclude(pk__in=charged)
        .select_related("learner", "route")
        .order_by("route__code", "learner__last_name")
    )
    rows = [
        {
            "allocation": allocation.pk,
            "admission_no": allocation.learner.admission_no,
            "name": allocation.learner.full_name,
            "route": allocation.route.title,
            "fare": allocation.fare,
        }
        for allocation in allocations
    ]
    return {
        "term": term.name,
        "rows": rows,
        "total_uncharged": len(rows),
        "total_fare": sum((row["fare"] for row in rows), ZERO),
    }
