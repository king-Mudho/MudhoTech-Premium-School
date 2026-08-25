"""
Logging an incident, dealing with it, and closing it.

Legacy's controller was correct and unreachable: 12 permission checks naming
codes that do not exist, against tables that were never created.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.discipline.models import Incident, IncidentAction, IncidentStatus
from apps.discipline.services import discipline_service
from apps.discipline.services.discipline_service import DisciplineError

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- logging


def test_an_incident_gets_a_reference(minor_incident):
    assert minor_incident.reference.startswith("INC")
    assert minor_incident.status == IncidentStatus.OPEN


def test_the_severity_defaults_from_the_type(minor_incident, serious_incident):
    """
    ★ BR-DIS-001. Legacy had no severity at all, so a late arrival and a fight
    were the same kind of row and nothing could be triaged.
    """
    assert minor_incident.severity == "minor"
    assert serious_incident.severity == "serious"


def test_a_reporter_can_raise_the_severity(tapiwa, lateness, year):
    """A type's default is a starting point, not a ceiling."""
    incident = discipline_service.log_incident(
        learner=tapiwa,
        incident_type=lateness,
        academic_year=year,
        description="Fifth time this week.",
        severity="moderate",
    )
    assert incident.severity == "moderate"


def test_the_class_section_is_taken_from_the_enrolment(
    minor_incident, tapiwa_enrolment, grade4
):
    """
    So the record still makes sense after the learner moves up. Legacy stored
    `class_id` and `section_id` as two loose columns.
    """
    assert minor_incident.class_section_id == grade4.pk


def test_an_incident_needs_a_description(tapiwa, lateness, year):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.log_incident(
            learner=tapiwa, incident_type=lateness, academic_year=year,
            description="   ",
        )
    assert exc.value.code == "description_required"


def test_an_incident_cannot_be_dated_in_the_future(tapiwa, lateness, year):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.log_incident(
            learner=tapiwa,
            incident_type=lateness,
            academic_year=year,
            description="Not yet happened.",
            occurred_on=timezone.localdate() + timedelta(days=1),
        )
    assert exc.value.code == "occurred_in_the_future"


def test_a_retired_type_cannot_be_used(tapiwa, lateness, year):
    lateness.is_active = False
    lateness.save(update_fields=["is_active"])
    with pytest.raises(DisciplineError) as exc:
        discipline_service.log_incident(
            learner=tapiwa, incident_type=lateness, academic_year=year,
            description="Late again.",
        )
    assert exc.value.code == "type_inactive"


# ---------------------------------------------------------------- actions


def test_actions_accumulate(minor_incident, reporter, head):
    """
    ★ BR-DIS-004. Legacy had a single `action_taken` column that each edit
    overwrote, so an incident could show only its most recent handling.
    """
    discipline_service.add_action(
        incident=minor_incident,
        action="Verbal warning given",
        taken_on=date(2026, 2, 10),
        taken_by=reporter,
    )
    discipline_service.add_action(
        incident=minor_incident,
        action="Guardian telephoned",
        taken_on=date(2026, 2, 11),
        taken_by=head,
    )

    actions = IncidentAction.objects.filter(incident=minor_incident)
    assert actions.count() == 2
    assert [a.action for a in actions] == [
        "Verbal warning given",
        "Guardian telephoned",
    ]


def test_the_first_action_moves_it_out_of_open(minor_incident):
    assert minor_incident.status == IncidentStatus.OPEN
    discipline_service.add_action(
        incident=minor_incident, action="Spoke to the learner",
        taken_on=date(2026, 2, 10),
    )
    minor_incident.refresh_from_db()
    assert minor_incident.status == IncidentStatus.IN_PROGRESS
    assert minor_incident.is_open


def test_an_action_cannot_predate_the_incident(minor_incident):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.add_action(
            incident=minor_incident, action="Impossible",
            taken_on=date(2026, 1, 1),
        )
    assert exc.value.code == "action_before_incident"


def test_an_action_needs_saying_what_was_done(minor_incident):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.add_action(incident=minor_incident, action="   ")
    assert exc.value.code == "action_required"


def test_a_closed_incident_takes_no_more_actions(minor_incident):
    discipline_service.resolve_incident(
        incident=minor_incident, outcome="Warned", resolved_on=date(2026, 2, 12)
    )
    with pytest.raises(DisciplineError) as exc:
        discipline_service.add_action(incident=minor_incident, action="Too late")
    assert exc.value.code == "incident_closed"


# ---------------------------------------------------------------- closing


def test_resolving_records_how_it_ended(minor_incident):
    """BR-DIS-003. Closing records a date; it does not delete the incident."""
    discipline_service.resolve_incident(
        incident=minor_incident,
        outcome="Verbal warning; guardian informed.",
        resolved_on=date(2026, 2, 12),
    )
    minor_incident.refresh_from_db()

    assert minor_incident.status == IncidentStatus.RESOLVED
    assert minor_incident.resolved_on == date(2026, 2, 12)
    assert not minor_incident.is_open
    assert Incident.objects.filter(pk=minor_incident.pk).exists()
    assert minor_incident.occurred_on == date(2026, 2, 10), "the date is untouched"


def test_a_serious_incident_must_record_an_outcome(serious_incident):
    """
    ★ BR-DIS-002. Closing a serious incident with a blank outcome is how a
    behaviour record becomes useless a year later.
    """
    with pytest.raises(DisciplineError) as exc:
        discipline_service.resolve_incident(incident=serious_incident, outcome="  ")
    assert exc.value.code == "outcome_required"


def test_a_minor_incident_needs_no_outcome(minor_incident):
    incident = discipline_service.resolve_incident(
        incident=minor_incident, outcome="", resolved_on=date(2026, 2, 12)
    )
    assert incident.status == IncidentStatus.RESOLVED


def test_resolving_before_it_happened_is_refused(minor_incident):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.resolve_incident(
            incident=minor_incident, outcome="x", resolved_on=date(2026, 1, 1)
        )
    assert exc.value.code == "resolved_before_occurred"


def test_an_incident_cannot_be_closed_twice(minor_incident):
    discipline_service.resolve_incident(
        incident=minor_incident, outcome="Warned", resolved_on=date(2026, 2, 12)
    )
    with pytest.raises(DisciplineError) as exc:
        discipline_service.resolve_incident(incident=minor_incident, outcome="Again")
    assert exc.value.code == "already_closed"


def test_withdrawing_says_why(minor_incident):
    """
    ★ BR-DIS-006. Legacy's `delete_incident_report($id)` removed the row —
    a behaviour record about a child, gone without trace.
    """
    discipline_service.withdraw_incident(
        incident=minor_incident, reason="Reported against the wrong learner."
    )
    minor_incident.refresh_from_db()

    assert minor_incident.status == IncidentStatus.WITHDRAWN
    assert minor_incident.withdrawn_reason == "Reported against the wrong learner."
    assert Incident.objects.filter(pk=minor_incident.pk).exists()


def test_withdrawing_needs_a_reason(minor_incident):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.withdraw_incident(incident=minor_incident, reason="  ")
    assert exc.value.code == "reason_required"


# ------------------------------------------------------------ the guardian


def test_recording_that_the_guardian_was_told(minor_incident):
    """Legacy had nowhere to record this."""
    discipline_service.record_guardian_informed(
        incident=minor_incident, informed_on=date(2026, 2, 11)
    )
    minor_incident.refresh_from_db()
    assert minor_incident.guardian_informed_on == date(2026, 2, 11)


def test_the_guardian_cannot_be_told_before_it_happened(minor_incident):
    with pytest.raises(DisciplineError) as exc:
        discipline_service.record_guardian_informed(
            incident=minor_incident, informed_on=date(2026, 1, 1)
        )
    assert exc.value.code == "informed_before_incident"


# ------------------------------------------------------------------ reports


def test_the_incident_log(minor_incident, serious_incident):
    result = discipline_service.incident_log()
    assert result["total"] == 2
    assert result["rows"][0]["reference"] == serious_incident.reference


def test_the_log_narrows_to_a_teachers_classes(
    minor_incident, rudo, rudo_enrolment, lateness, year, grade4, grade5
):
    """
    ★ BR-DIS-005. Legacy's list had a correct check nobody could satisfy, so it
    was Super-Admin-only and unnarrowed.
    """
    discipline_service.log_incident(
        learner=rudo, incident_type=lateness, academic_year=year,
        description="Late.",
    )
    assert discipline_service.incident_log()["total"] == 2
    assert discipline_service.incident_log(class_ids=[grade4.pk])["total"] == 1
    assert discipline_service.incident_log(class_ids=[grade5.pk])["total"] == 1


def test_the_log_filters_by_severity_and_status(minor_incident, serious_incident):
    assert discipline_service.incident_log(severity="serious")["total"] == 1
    assert discipline_service.incident_log(status="open")["total"] == 2

    discipline_service.resolve_incident(
        incident=minor_incident, outcome="Warned", resolved_on=date(2026, 2, 12)
    )
    assert discipline_service.incident_log(status="open")["total"] == 1


def test_follow_ups_are_the_serious_open_ones(minor_incident, serious_incident):
    """Legacy had no severity, so this question could not be asked."""
    result = discipline_service.follow_ups_due()

    assert result["total"] == 1
    assert result["rows"][0]["reference"] == serious_incident.reference
    assert result["rows"][0]["guardian_informed"] is False


def test_a_resolved_serious_incident_leaves_the_follow_ups(serious_incident):
    discipline_service.resolve_incident(
        incident=serious_incident,
        outcome="Both learners suspended for two days.",
        resolved_on=date(2026, 3, 4),
    )
    assert discipline_service.follow_ups_due()["total"] == 0


def test_the_learner_record_shows_every_action(minor_incident, tapiwa, reporter):
    discipline_service.add_action(
        incident=minor_incident, action="Verbal warning", taken_on=date(2026, 2, 10),
        taken_by=reporter,
    )
    discipline_service.add_action(
        incident=minor_incident, action="Guardian telephoned",
        taken_on=date(2026, 2, 11),
    )

    result = discipline_service.learner_record(learner=tapiwa)
    assert len(result["rows"]) == 1
    assert len(result["rows"][0]["actions"]) == 2
    assert result["rows"][0]["actions"][0]["taken_by"] == "Chipo Dube"


def test_the_learner_record_reads_oldest_first(
    minor_incident, serious_incident, tapiwa
):
    result = discipline_service.learner_record(learner=tapiwa)
    assert [row["occurred_on"] for row in result["rows"]] == [
        date(2026, 2, 10),
        date(2026, 3, 2),
    ]


def test_a_learner_with_no_incidents(rudo):
    assert discipline_service.learner_record(learner=rudo)["rows"] == []


def test_the_type_summary(minor_incident, serious_incident, lateness):
    result = discipline_service.summary_by_type()
    row = next(r for r in result["rows"] if r["name"] == "Late to class")

    assert row["total"] == 1
    assert row["open"] == 1
    assert row["closed"] == 0
    assert result["total"] == 2

    discipline_service.resolve_incident(
        incident=minor_incident, outcome="Warned", resolved_on=date(2026, 2, 12)
    )
    result = discipline_service.summary_by_type()
    row = next(r for r in result["rows"] if r["name"] == "Late to class")
    assert row["open"] == 0
    assert row["closed"] == 1


def test_unused_types_are_left_out_of_the_summary(minor_incident, fighting):
    result = discipline_service.summary_by_type()
    assert all(row["name"] != "Fighting" for row in result["rows"])
