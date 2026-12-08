"""
Logging an incident, dealing with it, and closing it.

Legacy's controller was correct and unreachable: 12 permission checks naming
codes that do not exist, against tables that were never created, behind a
Super-Admin short-circuit that compares the role's *name*.

BR-DIS-001  An incident has a severity, so it can be triaged.
BR-DIS-002  A serious or critical incident cannot be closed without an outcome.
BR-DIS-003  Closing records a date; it does not delete the incident.
BR-DIS-004  Actions accumulate; they do not overwrite one another.
BR-DIS-005  A teacher logs and sees incidents for their own class-sections.
BR-DIS-006  A withdrawn report says why it was withdrawn.
BR-DIS-007  Only an open incident can be edited, and an edit keeps the rules
            of logging (no future date, not after its own actions, no
            retired type).
BR-DIS-008  No action, resolution or guardian notice is dated in the future.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.discipline.models import (
    ESCALATED_SEVERITIES,
    Incident,
    IncidentAction,
    IncidentStatus,
    IncidentType,
    Severity,
)


class DisciplineError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _not_in_the_future(day, what):
    """BR-DIS-008. What follows an incident cannot be dated ahead of today."""
    if day > timezone.localdate():
        raise DisciplineError("in_the_future", f"{what} cannot be dated in the future.")


def in_classes(queryset, classes):
    """
    BR-DIS-005. Narrow incidents to (class-section, academic year) pairs.

    A section is reused every year, so the class alone is not enough: having
    taught Grade 4 A last year does not make this year's Grade 4 A yours.
    """
    match = Q(pk__in=[])
    for class_section_id, academic_year_id in classes:
        match |= Q(class_section_id=class_section_id, academic_year_id=academic_year_id)
    return queryset.filter(match)


def own_classes(user):
    """The (class-section, year) pairs a user taught or was class teacher of."""
    from apps.academics.models import ClassTeacher, SubjectAllocation

    pairs = set(
        SubjectAllocation.objects.filter(teacher=user).values_list(
            "class_section_id", "academic_year_id"
        )
    )
    pairs |= set(
        ClassTeacher.objects.filter(teacher=user).values_list(
            "class_section_id", "academic_year_id"
        )
    )
    return sorted(pairs)


def open_incidents(*, learner=None, class_ids=None, severity=None, classes=None):
    """
    Incidents nobody has closed. Derived from the status — there is no flag.
    """
    queryset = Incident.objects.filter(
        status__in=(IncidentStatus.OPEN, IncidentStatus.IN_PROGRESS)
    ).select_related("learner", "incident_type__category", "reported_by")
    if learner is not None:
        queryset = queryset.filter(learner=learner)
    if severity is not None:
        queryset = queryset.filter(severity=severity)
    if class_ids is not None:
        queryset = queryset.filter(class_section_id__in=class_ids)
    if classes is not None:
        queryset = in_classes(queryset, classes)
    return queryset


@transaction.atomic
def log_incident(
    *,
    learner,
    incident_type,
    academic_year,
    description,
    occurred_on=None,
    severity=None,
    class_section=None,
    location="",
    reported_by=None,
    reported_to=None,
    user=None,
) -> Incident:
    """
    Record something that happened.

    ★ BR-DIS-001 — severity defaults from the incident type but can be raised.
    Legacy had no severity at all, so a late arrival and a serious assault were
    the same kind of row and nothing could be triaged.
    """
    from apps.schoolsettings.services import numbering_service

    if not description.strip():
        raise DisciplineError(
            "description_required", "An incident needs a description."
        )
    if not incident_type.is_active:
        raise DisciplineError(
            "type_inactive", f"{incident_type.label} is no longer in use."
        )

    occurred_on = occurred_on or timezone.localdate()
    if occurred_on > timezone.localdate():
        raise DisciplineError(
            "occurred_in_the_future", "An incident cannot be dated in the future."
        )

    # Fall back to the learner's current class-section, so the record still makes
    # sense after they move up.
    if class_section is None:
        enrolment = (
            learner.enrolments.filter(academic_year=academic_year)
            .select_related("class_section")
            .first()
        )
        class_section = enrolment.class_section if enrolment else None

    return Incident.objects.create(
        reference=numbering_service.allocate("incident"),
        learner=learner,
        class_section=class_section,
        academic_year=academic_year,
        incident_type=incident_type,
        severity=severity or incident_type.default_severity,
        occurred_on=occurred_on,
        location=location,
        description=description.strip(),
        reported_by=reported_by,
        reported_to=reported_to,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def add_action(
    *, incident, action, taken_on=None, detail="", taken_by=None, user=None
) -> IncidentAction:
    """
    BR-DIS-004. Record a step taken.

    ★ Legacy had a single `action_taken` column that each edit overwrote, so an
    incident could show only its most recent handling.
    """
    if not incident.is_open:
        raise DisciplineError(
            "incident_closed",
            f"{incident.reference} is {incident.get_status_display().lower()}.",
        )
    if not action.strip():
        raise DisciplineError("action_required", "Say what was done.")

    taken_on = taken_on or timezone.localdate()
    _not_in_the_future(taken_on, "An action")
    if taken_on < incident.occurred_on:
        raise DisciplineError(
            "action_before_incident",
            f"The incident was on {incident.occurred_on}; an action cannot "
            f"predate it.",
        )

    entry = IncidentAction.objects.create(
        incident=incident,
        taken_on=taken_on,
        action=action.strip(),
        detail=detail,
        taken_by=taken_by,
        created_by=user,
        updated_by=user,
    )

    # Move it out of Open on the first action taken.
    if incident.status == IncidentStatus.OPEN:
        incident.status = IncidentStatus.IN_PROGRESS
        incident.updated_by = user
        incident.save(update_fields=["status", "updated_by", "updated_at"])

    return entry


@transaction.atomic
def resolve_incident(
    *, incident, outcome, resolved_on=None, resolved_by=None, user=None
) -> Incident:
    """
    BR-DIS-002/003. Close it, saying how it ended.

    A serious or critical incident must have an outcome recorded — closing one
    with a blank outcome is how a behaviour record becomes useless later.
    """
    if not incident.is_open:
        raise DisciplineError(
            "already_closed",
            f"{incident.reference} is already "
            f"{incident.get_status_display().lower()}.",
        )
    if incident.severity in ESCALATED_SEVERITIES and not outcome.strip():
        raise DisciplineError(
            "outcome_required",
            f"A {incident.get_severity_display().lower()} incident must record "
            "how it was resolved.",
        )

    resolved_on = resolved_on or timezone.localdate()
    _not_in_the_future(resolved_on, "A resolution")
    if resolved_on < incident.occurred_on:
        raise DisciplineError(
            "resolved_before_occurred",
            f"The incident was on {incident.occurred_on}; it cannot be resolved "
            f"on {resolved_on}.",
        )

    incident.status = IncidentStatus.RESOLVED
    incident.outcome = outcome.strip()
    incident.resolved_on = resolved_on
    incident.resolved_by = resolved_by
    incident.updated_by = user
    incident.save(
        update_fields=[
            "status", "outcome", "resolved_on", "resolved_by", "updated_by",
            "updated_at",
        ]
    )
    return incident


@transaction.atomic
def withdraw_incident(*, incident, reason, user=None) -> Incident:
    """
    BR-DIS-006. A report made in error is withdrawn, and says why.

    ★ Not deleted. Legacy's `delete_incident_report($id)` removed the row —
    a behaviour record about a child, gone without trace.
    """
    if not incident.is_open:
        raise DisciplineError(
            "already_closed",
            f"{incident.reference} is already "
            f"{incident.get_status_display().lower()}.",
        )
    if not reason.strip():
        raise DisciplineError(
            "reason_required", "Say why the report is being withdrawn."
        )

    incident.status = IncidentStatus.WITHDRAWN
    incident.withdrawn_reason = reason.strip()
    incident.updated_by = user
    incident.save(
        update_fields=["status", "withdrawn_reason", "updated_by", "updated_at"]
    )
    return incident


@transaction.atomic
def record_guardian_informed(*, incident, informed_on=None, user=None) -> Incident:
    """Note that the guardian has been told. Legacy had nowhere to record it."""
    informed_on = informed_on or timezone.localdate()
    _not_in_the_future(informed_on, "Telling the guardian")
    if informed_on < incident.occurred_on:
        raise DisciplineError(
            "informed_before_incident",
            f"The incident was on {incident.occurred_on}.",
        )

    incident.guardian_informed_on = informed_on
    incident.updated_by = user
    incident.save(
        update_fields=["guardian_informed_on", "updated_by", "updated_at"]
    )
    return incident


def check_edit(*, incident, changes):
    """
    BR-DIS-007. Whether `changes` may be saved to `incident`.

    A resolved or withdrawn incident is a settled record: editing it could,
    for one, raise a minor incident closed without an outcome to critical.
    An open one is held to the rules it was logged under.
    """
    if not incident.is_open:
        raise DisciplineError(
            "incident_closed",
            f"{incident.reference} is {incident.get_status_display().lower()} "
            "and cannot be edited.",
        )
    if "description" in changes and not changes["description"].strip():
        raise DisciplineError("description_required", "An incident needs a description.")
    incident_type = changes.get("incident_type")
    if incident_type is not None and incident_type.pk != incident.incident_type_id:
        if not incident_type.is_active:
            raise DisciplineError(
                "type_inactive", f"{incident_type.label} is no longer in use."
            )
    occurred_on = changes.get("occurred_on")
    if occurred_on is not None:
        if occurred_on > timezone.localdate():
            raise DisciplineError(
                "occurred_in_the_future", "An incident cannot be dated in the future."
            )
        first = incident.actions.order_by("taken_on").values_list("taken_on", flat=True).first()
        if first is not None and occurred_on > first:
            raise DisciplineError(
                "occurred_after_action",
                f"An action was taken on {first}; the incident cannot be dated after it.",
            )
        if incident.guardian_informed_on and occurred_on > incident.guardian_informed_on:
            raise DisciplineError(
                "occurred_after_action",
                f"The guardian was told on {incident.guardian_informed_on}; the "
                "incident cannot be dated after it.",
            )


# ------------------------------------------------------------------- reports


def incident_log(
    *, date_from=None, date_to=None, class_section=None, severity=None,
    status=None, class_ids=None, classes=None,
):
    """
    What has been logged.

    ★ BR-DIS-005 — `class_ids` narrows this to a teacher's own class-sections.
    Legacy's list had a correct `incident can_view` check that nobody could
    satisfy, so the screen was Super-Admin-only and unnarrowed.
    """
    incidents = Incident.objects.select_related(
        "learner", "incident_type__category", "class_section", "reported_by",
        "reported_to",
    )
    if date_from:
        incidents = incidents.filter(occurred_on__gte=date_from)
    if date_to:
        incidents = incidents.filter(occurred_on__lte=date_to)
    if class_section is not None:
        incidents = incidents.filter(class_section=class_section)
    if severity:
        incidents = incidents.filter(severity=severity)
    if status:
        incidents = incidents.filter(status=status)
    if class_ids is not None:
        incidents = incidents.filter(class_section_id__in=class_ids)
    if classes is not None:
        incidents = in_classes(incidents, classes)

    rows = []
    for incident in incidents.order_by("-occurred_on", "-id"):
        rows.append(
            {
                "incident": incident.pk,
                "reference": incident.reference,
                "learner": incident.learner_id,
                "admission_no": incident.learner.admission_no,
                "name": incident.learner.full_name,
                "class_section": (
                    str(incident.class_section) if incident.class_section_id else ""
                ),
                "category": incident.incident_type.category.name,
                "type": incident.incident_type.name,
                "severity": incident.severity,
                "severity_display": incident.get_severity_display(),
                "occurred_on": incident.occurred_on,
                "status": incident.status,
                "status_display": incident.get_status_display(),
                "reported_by": (
                    incident.reported_by.full_name if incident.reported_by_id else ""
                ),
                "guardian_informed_on": incident.guardian_informed_on,
            }
        )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": len(rows),
    }


def follow_ups_due(*, class_ids=None, classes=None):
    """
    Serious and critical incidents nobody has closed.

    Legacy had no severity, so this question could not be asked at all.
    """
    incidents = open_incidents(class_ids=class_ids, classes=classes).filter(
        severity__in=ESCALATED_SEVERITIES
    )

    today = timezone.localdate()
    rows = [
        {
            "incident": incident.pk,
            "reference": incident.reference,
            "admission_no": incident.learner.admission_no,
            "name": incident.learner.full_name,
            "type": incident.incident_type.name,
            "severity": incident.severity,
            "severity_display": incident.get_severity_display(),
            "occurred_on": incident.occurred_on,
            "days_open": (today - incident.occurred_on).days,
            "guardian_informed": incident.guardian_informed_on is not None,
        }
        for incident in incidents.order_by("occurred_on")
    ]
    return {"as_of": today, "rows": rows, "total": len(rows)}


def learner_record(*, learner):
    """
    A learner's behaviour record, oldest first, with every action taken.

    ★ Legacy overwrote `action_taken` on each edit, so only the most recent
    handling survived.
    """
    incidents = (
        Incident.objects.filter(learner=learner)
        .select_related("incident_type__category", "reported_by", "resolved_by")
        .prefetch_related("actions")
        .order_by("occurred_on", "id")
    )
    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "rows": [
            {
                "incident": incident.pk,
                "reference": incident.reference,
                "category": incident.incident_type.category.name,
                "type": incident.incident_type.name,
                "severity": incident.severity,
                "severity_display": incident.get_severity_display(),
                "occurred_on": incident.occurred_on,
                "description": incident.description,
                "status": incident.status,
                "status_display": incident.get_status_display(),
                "outcome": incident.outcome,
                "resolved_on": incident.resolved_on,
                "withdrawn_reason": incident.withdrawn_reason,
                "actions": [
                    {
                        "taken_on": entry.taken_on,
                        "action": entry.action,
                        "taken_by": (
                            entry.taken_by.full_name if entry.taken_by_id else ""
                        ),
                    }
                    for entry in incident.actions.all()
                ],
            }
            for incident in incidents
        ],
    }


def summary_by_type(*, date_from=None, date_to=None):
    """How many of each kind, and how many are still open."""
    incidents = Incident.objects.all()
    if date_from:
        incidents = incidents.filter(occurred_on__gte=date_from)
    if date_to:
        incidents = incidents.filter(occurred_on__lte=date_to)

    rows = []
    for incident_type in IncidentType.objects.select_related("category").annotate(
        total=Count(
            "incidents",
            filter=Q(incidents__in=incidents),
        ),
        open_count=Count(
            "incidents",
            filter=Q(incidents__in=incidents)
            & Q(
                incidents__status__in=(
                    IncidentStatus.OPEN,
                    IncidentStatus.IN_PROGRESS,
                )
            ),
        ),
    ):
        if incident_type.total == 0:
            continue
        rows.append(
            {
                "type": incident_type.pk,
                "category": incident_type.category.name,
                "name": incident_type.name,
                "default_severity": incident_type.get_default_severity_display(),
                "total": incident_type.total,
                "open": incident_type.open_count,
                "closed": incident_type.total - incident_type.open_count,
            }
        )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": sum(row["total"] for row in rows),
    }
