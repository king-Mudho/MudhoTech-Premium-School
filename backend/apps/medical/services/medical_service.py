"""
Health records, and who is allowed to see what.

Legacy gated all of this on the Academics `class` permission, let a `can_view`
grant write a record, left `edit()` unguarded entirely, kept no audit trail, and
deleted a **department** when you pressed delete.

BR-MED-001  An alert says what to do, not just what is wrong.
BR-MED-002  A class teacher sees safety-critical alerts, never clinical records.
BR-MED-003  Every read of a clinical record is logged.
BR-MED-004  Deleting a medical row deletes that row and nothing else.
BR-MED-005  An expired alert stops appearing without being destroyed.
BR-MED-006  The learner, the practitioner and the allergy are keys, not strings.
BR-MED-007  Staff lists show learners on roll now: a class means this year's
            class, and a learner who has left drops off (their alerts are kept).
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.medical.models import (
    AccessAction,
    AlertKind,
    AlertSeverity,
    MedicalAccessLog,
    MedicalAlert,
    MedicalRecord,
    STAFF_VISIBLE_SEVERITIES,
)


class MedicalError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


# --------------------------------------------------------------------- alerts


def _current_class_learners(class_ids):
    """BR-MED-007. Learners in these classes this year, not in any year ever."""
    from apps.learners.models import Enrolment

    return Enrolment.objects.filter(
        class_section_id__in=class_ids,
        academic_year__is_current=True,
        is_active=True,
    ).values("learner_id")


def active_alerts(*, learner=None, as_of=None, staff_visible_only=False):
    """
    Standing alerts.

    "Active" is derived from `is_active` and the dates — legacy had
    `active int(11)` and no dates at all, so an alert for a broken arm stayed on
    the record for ever.
    """
    as_of = as_of or timezone.localdate()

    queryset = MedicalAlert.objects.filter(is_active=True).filter(
        Q(starts_on__isnull=True) | Q(starts_on__lte=as_of)
    ).filter(Q(ends_on__isnull=True) | Q(ends_on__gte=as_of))

    if learner is not None:
        queryset = queryset.filter(learner=learner)
    if staff_visible_only:
        queryset = queryset.filter(severity__in=STAFF_VISIBLE_SEVERITIES)
    return queryset.select_related("learner", "allergy_type")


@transaction.atomic
def raise_alert(
    *,
    learner,
    kind,
    summary,
    severity=AlertSeverity.MODERATE,
    allergy_type=None,
    action_required="",
    medication_location="",
    starts_on=None,
    ends_on=None,
    user=None,
) -> MedicalAlert:
    """
    BR-MED-001. Record something staff need to act on.

    An allergy alert must name the allergy from the register: legacy typed it
    into `medical_details.allergy varchar(200)` each time, so "peanut",
    "peanuts" and "Peanut" were three different allergies.
    """
    if kind == AlertKind.ALLERGY and allergy_type is None:
        raise MedicalError(
            "allergy_type_required",
            "An allergy alert must name the allergy from the register.",
        )
    if not summary.strip():
        raise MedicalError(
            "summary_required", "An alert needs a one-line summary staff can read."
        )
    if (
        severity in STAFF_VISIBLE_SEVERITIES
        and not action_required.strip()
    ):
        raise MedicalError(
            "action_required",
            "A severe or life-threatening alert must say what to do about it.",
        )
    if starts_on and ends_on and ends_on < starts_on:
        raise MedicalError(
            "ends_before_starts", "An alert cannot end before it starts."
        )

    return MedicalAlert.objects.create(
        learner=learner,
        kind=kind,
        allergy_type=allergy_type,
        summary=summary.strip(),
        severity=severity,
        action_required=action_required.strip(),
        medication_location=medication_location,
        starts_on=starts_on,
        ends_on=ends_on,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def withdraw_alert(*, alert, ended_on=None, user=None) -> MedicalAlert:
    """
    BR-MED-005. Stand an alert down without destroying it.

    ★ Legacy's delete would have removed a **department** instead, so nothing
    was ever withdrawn correctly.
    """
    if not alert.is_active:
        raise MedicalError("already_withdrawn", "That alert is already withdrawn.")

    alert.is_active = False
    alert.ends_on = ended_on or timezone.localdate()
    alert.updated_by = user
    alert.save(update_fields=["is_active", "ends_on", "updated_by", "updated_at"])
    return alert


def staff_alerts(*, class_section=None, class_ids=None, as_of=None, learner_ids=None):
    """
    ★ BR-MED-002. What a class teacher is shown.

    Severe and life-threatening alerts only, and only the line that says what to
    do. No condition history, no practitioner, no clinical notes — those need
    `medical.record`, and reading one is logged.

    Legacy had one undifferentiated record behind one borrowed permission, so a
    teacher either saw everything or nothing.
    """
    # BR-MED-007. Only learners on roll; a withdrawn learner's alert is kept
    # but no longer shown to staff.
    alerts = active_alerts(as_of=as_of, staff_visible_only=True).filter(
        learner__is_active=True, learner__deleted_at__isnull=True
    )
    if learner_ids is not None:
        alerts = alerts.filter(learner_id__in=learner_ids)
    if class_ids is not None:
        alerts = alerts.filter(learner_id__in=_current_class_learners(class_ids))
    if class_section is not None:
        alerts = alerts.filter(learner_id__in=_current_class_learners([class_section.pk]))

    rows = []
    for alert in alerts.order_by("learner__last_name", "learner__first_name"):
        rows.append(
            {
                "alert": alert.pk,
                "learner": alert.learner_id,
                "admission_no": alert.learner.admission_no,
                "name": alert.learner.full_name,
                "kind": alert.get_kind_display(),
                "summary": alert.summary,
                "severity": alert.severity,
                "severity_display": alert.get_severity_display(),
                "action_required": alert.action_required,
                "medication_location": alert.medication_location,
            }
        )
    return {"as_of": as_of or timezone.localdate(), "rows": rows, "total": len(rows)}


# -------------------------------------------------------------------- records


@transaction.atomic
def record_consultation(
    *,
    learner,
    condition,
    recorded_on=None,
    practitioner=None,
    alert=None,
    duration="",
    symptoms="",
    treatment="",
    outcome="",
    follow_up_on=None,
    reported_by="",
    user=None,
) -> MedicalRecord:
    """
    Write a clinical note.

    ★ In legacy this happened inside `index()`, gated on `class can_view` — so a
    grant to *look at the class list* was enough to write a child's health
    record. Here it needs `medical.record` `add`.
    """
    if not condition.strip():
        raise MedicalError("condition_required", "A record needs a condition.")

    recorded_on = recorded_on or timezone.localdate()
    if follow_up_on and follow_up_on < recorded_on:
        raise MedicalError(
            "follow_up_before_record",
            "A follow-up cannot be earlier than the consultation.",
        )
    if alert is not None and alert.learner_id != learner.pk:
        raise MedicalError(
            "alert_learner_mismatch",
            "That alert belongs to a different learner.",
        )

    return MedicalRecord.objects.create(
        learner=learner,
        practitioner=practitioner,
        alert=alert,
        recorded_on=recorded_on,
        condition=condition.strip(),
        duration=duration,
        symptoms=symptoms,
        treatment=treatment,
        outcome=outcome,
        follow_up_on=follow_up_on,
        reported_by=reported_by,
        created_by=user,
        updated_by=user,
    )


def log_access(*, user, learner, action, record=None, note=""):
    """
    BR-MED-003. Append-only. Legacy logged nothing at all.

    Called by the view at the point the data is actually handed over, not by the
    queryset — a query that returns nothing is not an access.
    """
    return MedicalAccessLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        learner=learner,
        action=action,
        record=record,
        note=note[:200],
    )


def learner_history(*, learner, user=None):
    """
    A learner's clinical records, oldest first — and a log entry saying who
    asked.
    """
    records = (
        MedicalRecord.objects.filter(learner=learner)
        .select_related("practitioner", "alert")
        .order_by("recorded_on", "id")
    )
    rows = [
        {
            "record": record.pk,
            "recorded_on": record.recorded_on,
            "condition": record.condition,
            "duration": record.duration,
            "practitioner": (
                record.practitioner.name if record.practitioner_id else ""
            ),
            "symptoms": record.symptoms,
            "treatment": record.treatment,
            "outcome": record.outcome,
            "follow_up_on": record.follow_up_on,
            "reported_by": record.reported_by,
        }
        for record in records
    ]

    if user is not None:
        log_access(
            user=user,
            learner=learner,
            action=AccessAction.LIST_RECORDS,
            note=f"{len(rows)} record(s)",
        )

    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "rows": rows,
        "total": len(rows),
    }


def follow_ups_due(*, as_of=None, class_ids=None):
    """
    Consultations with a follow-up date that has arrived.

    Legacy had nowhere to put a follow-up date, so nothing could chase one.
    """
    as_of = as_of or timezone.localdate()
    records = (
        MedicalRecord.objects.filter(
            follow_up_on__isnull=False, follow_up_on__lte=as_of
        )
        .select_related("learner", "practitioner")
        .order_by("follow_up_on", "learner__last_name")
    )
    if class_ids is not None:
        records = records.filter(learner_id__in=_current_class_learners(class_ids))

    return {
        "as_of": as_of,
        "rows": [
            {
                "record": record.pk,
                "learner": record.learner_id,
                "admission_no": record.learner.admission_no,
                "name": record.learner.full_name,
                "condition": record.condition,
                "recorded_on": record.recorded_on,
                "follow_up_on": record.follow_up_on,
                "days_overdue": (as_of - record.follow_up_on).days,
                "practitioner": (
                    record.practitioner.name if record.practitioner_id else ""
                ),
            }
            for record in records
        ],
        "total": records.count(),
    }


def access_report(*, learner=None, user=None, date_from=None, date_to=None):
    """
    Who has looked at health data.

    The report legacy could not produce, because nothing was recorded.
    """
    logs = MedicalAccessLog.objects.select_related("user", "learner")
    if learner is not None:
        logs = logs.filter(learner=learner)
    if user is not None:
        logs = logs.filter(user=user)
    if date_from:
        logs = logs.filter(accessed_at__date__gte=date_from)
    if date_to:
        logs = logs.filter(accessed_at__date__lte=date_to)

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": [
            {
                "id": log.pk,
                "user": log.user.get_username() if log.user_id else "(deleted user)",
                "learner": log.learner.full_name,
                "admission_no": log.learner.admission_no,
                "action": log.get_action_display(),
                "accessed_at": log.accessed_at,
                "note": log.note,
            }
            for log in logs[:500]
        ],
        "total": logs.count(),
    }
