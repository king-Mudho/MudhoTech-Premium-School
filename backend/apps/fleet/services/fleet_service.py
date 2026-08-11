"""
Fleet management and vehicle expense analysis.

BR-FLT-001  A vehicle owns a cost centre, created with it.
BR-FLT-002  Expenditure attaches to a vehicle by key, never by number string.
BR-FLT-003  "All vehicles" means all *attributed* spend, never the whole cash book.
BR-FLT-004  A vehicle with expenditure is retired, never deleted.
BR-FLT-005  Cost per kilometre needs odometer readings, so they are recorded.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.core.fields import ZERO
from apps.finance.models import CostCentre
from apps.fleet.models import OdometerReading, Vehicle, VehicleStatus

QUANTUM = Decimal("0.0001")


class FleetError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


@transaction.atomic
def register_vehicle(*, registration, user=None, **extra) -> Vehicle:
    """
    Add a vehicle, giving it its own cost centre.

    The cost centre is what makes spend attributable. Creating them together
    means a vehicle can never exist without somewhere to book its costs — the
    situation legacy was permanently in, since attribution was a free-text
    column that nothing populated consistently.
    """
    registration = registration.strip().upper()
    if not registration:
        raise FleetError("no_registration", "A vehicle needs a registration number.")
    if Vehicle.objects.filter(registration=registration).exists():
        raise FleetError(
            "duplicate_registration", f"{registration} is already on the fleet."
        )

    cost_centre = CostCentre.objects.create(
        code=f"VEH-{registration}",
        name=f"Vehicle {registration}",
        kind=CostCentre.Kind.VEHICLE,
        created_by=user,
        updated_by=user,
    )
    return Vehicle.objects.create(
        registration=registration,
        cost_centre=cost_centre,
        created_by=user,
        updated_by=user,
        **extra,
    )


@transaction.atomic
def retire_vehicle(*, vehicle, status=VehicleStatus.DISPOSED, user=None) -> Vehicle:
    """
    BR-FLT-004. A vehicle carrying expenditure is retired, not deleted — its
    cost centre still has ledger lines pointing at it.
    """
    vehicle.status = status
    vehicle.updated_by = user
    vehicle.save(update_fields=["status", "updated_by", "updated_at"])

    vehicle.cost_centre.is_active = False
    vehicle.cost_centre.save(update_fields=["is_active", "updated_at"])
    return vehicle


@transaction.atomic
def record_reading(*, vehicle, read_on, kilometres, note="", user=None):
    """
    Record an odometer reading.

    Refused if it would go backwards — an odometer that falls means either a
    typo or a replaced instrument, and silently accepting it would corrupt every
    cost-per-kilometre figure after it.
    """
    previous = (
        OdometerReading.objects.filter(vehicle=vehicle, read_on__lt=read_on)
        .order_by("-read_on")
        .first()
    )
    if previous and kilometres < previous.kilometres:
        raise FleetError(
            "odometer_went_backwards",
            f"{kilometres:,} km is below the reading of {previous.kilometres:,} km "
            f"on {previous.read_on}.",
        )
    later = (
        OdometerReading.objects.filter(vehicle=vehicle, read_on__gt=read_on)
        .order_by("read_on")
        .first()
    )
    if later and kilometres > later.kilometres:
        raise FleetError(
            "odometer_went_backwards",
            f"{kilometres:,} km is above the later reading of {later.kilometres:,} km "
            f"on {later.read_on}.",
        )

    return OdometerReading.objects.update_or_create(
        vehicle=vehicle,
        read_on=read_on,
        defaults={"kilometres": kilometres, "note": note, "updated_by": user},
    )[0]


def distance_travelled(*, vehicle, date_from=None, date_to=None):
    """
    Kilometres covered between the first and last reading in the window.

    Returns None when there are fewer than two readings — a single reading says
    where the odometer stood, not how far the vehicle went. Returning zero
    instead would make cost per kilometre look infinite.
    """
    readings = OdometerReading.objects.filter(vehicle=vehicle)
    if date_from:
        readings = readings.filter(read_on__gte=date_from)
    if date_to:
        readings = readings.filter(read_on__lte=date_to)

    first = readings.order_by("read_on").first()
    last = readings.order_by("-read_on").first()
    if first is None or last is None or first.pk == last.pk:
        return None
    return last.kilometres - first.kilometres


def expense_summary(*, date_from=None, date_to=None, vehicle=None):
    """
    What each vehicle cost over a period, with cost per kilometre where the
    readings allow it.

    BR-FLT-003 — "all vehicles" means every vehicle cost centre, and nothing
    else. Legacy's equivalent dropped the filter and returned the whole cash
    book.
    """
    from apps.finance.services import ledger_service

    vehicles = Vehicle.objects.select_related("cost_centre").order_by("registration")
    if vehicle is not None:
        vehicles = vehicles.filter(pk=vehicle.pk)

    analysis = ledger_service.cost_centre_analysis(
        kind=CostCentre.Kind.VEHICLE, date_from=date_from, date_to=date_to
    )
    by_centre = {row["cost_centre"]: row for row in analysis["rows"]}

    rows = []
    total = ZERO
    for item in vehicles:
        figures = by_centre.get(item.cost_centre_id)
        spend = figures["net"] if figures else ZERO
        kilometres = distance_travelled(
            vehicle=item, date_from=date_from, date_to=date_to
        )
        rows.append(
            {
                "vehicle": item.pk,
                "registration": item.registration,
                "description": f"{item.make} {item.model}".strip(),
                "status": item.status,
                "spend": spend,
                "kilometres": kilometres,
                "cost_per_km": (
                    _q(spend / Decimal(kilometres))
                    if kilometres and kilometres > 0 and spend > ZERO
                    else None
                ),
            }
        )
        total += spend

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": total,
    }


def expense_detail(*, vehicle, date_from=None, date_to=None):
    """Every ledger line booked against one vehicle — the drill-down."""
    from apps.finance.services import ledger_service

    result = ledger_service.cost_centre_detail(
        cost_centre=vehicle.cost_centre, date_from=date_from, date_to=date_to
    )
    result["vehicle"] = {
        "id": vehicle.pk,
        "registration": vehicle.registration,
        "description": f"{vehicle.make} {vehicle.model}".strip(),
    }
    kilometres = distance_travelled(
        vehicle=vehicle, date_from=date_from, date_to=date_to
    )
    result["kilometres"] = kilometres
    result["cost_per_km"] = (
        _q(result["total"] / Decimal(kilometres))
        if kilometres and kilometres > 0 and result["total"] > ZERO
        else None
    )
    return result
