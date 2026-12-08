"""
Report cards: drafting, publishing and correcting (pack layouts).

BR-EXM-010  Report cards draw only on published exams.
BR-EXM-011  Publishing freezes the computed values, the comments and the drawn
            pages with their SHA-256; drafts are always computed live.
BR-EXM-012  A published report is never edited; a correction is a new version
            that supersedes it when published.
BR-EXM-013  At most one draft and one published report per learner and exam
            (term) or per learner and year (annual).
BR-EXM-014  Absent, not recorded and pending marks are shown as such and are
            never counted as zero.
BR-EXM-015  Term score = marks obtained / full marks over the papers with a
            mark. Annual subject score = the average of that subject's term
            scores; annual overall = the average of the term overall scores.
            Terms without a result are left out, not counted as zero. Scores
            are rounded to one decimal place, half up.
BR-EXM-016  Annual reports take exactly one published exam per term of the
            same academic year.
"""

import hashlib
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.academics.models import ClassTeacher
from apps.examinations.models import Exam, ExamPaper, ExamResult, ReportCard
from apps.examinations.reportcards import LAYOUT_REVISION, layout_for
from apps.examinations.reportcards.render import Rendered, render_report
from apps.examinations.services.marks_service import ExaminationError, grade_for
from apps.learners.models import Enrolment

ONE_DP = Decimal("0.1")
TEXT_LIMIT = 1200

LEGEND = (
    "Absent: did not sit the paper. Not recorded: no mark has been entered. "
    "Pending: sat, mark not yet entered. None of these counts as zero."
)
ANNUAL_POLICY = (
    "Annual scores average the terms that have a result, each term weighted equally."
)


def _round(value):
    return value.quantize(ONE_DP, rounding=ROUND_HALF_UP) if value is not None else None


def _num(value) -> str:
    """45.00 -> "45", 45.50 -> "45.5"."""
    if value is None:
        return "—"
    text = f"{Decimal(value).normalize():f}"
    return text


def _pct(value) -> str:
    if value is None:
        return "—"
    return f"{_num(_round(value))}%"


def _display_date(value) -> str:
    return f"{value.day} {value:%B %Y}" if value else ""


# ----------------------------------------------------------------- validation


def _check_exam(exam, enrolment):
    if exam.academic_year_id != enrolment.academic_year_id:
        raise ExaminationError("exam_year_mismatch", "The exam and the learner's enrolment are in different years.")
    if not exam.is_published:  # BR-EXM-010
        raise ExaminationError(
            "exam_not_published", f"{exam.name} has not been published, so no report card can use it."
        )


def _ordered_annual_exams(exams, academic_year):
    """BR-EXM-016. One published exam per term of one year, in term order."""
    exams = list(exams)
    if not exams:
        raise ExaminationError("annual_needs_exams", "Choose one published exam for each term.")
    terms = set()
    for exam in exams:
        if exam.academic_year_id != academic_year.id:
            raise ExaminationError("exam_year_mismatch", f"{exam.name} is from a different academic year.")
        if exam.term_id is None:
            raise ExaminationError("exam_without_term", f"{exam.name} is not linked to a term.")
        if exam.term_id in terms:
            raise ExaminationError("duplicate_term", "Choose only one exam for each term.")
        if not exam.is_published:
            raise ExaminationError("exam_not_published", f"{exam.name} has not been published.")
        terms.add(exam.term_id)
    return sorted(exams, key=lambda e: e.term.sequence)


# ------------------------------------------------------------------- snapshot


def _papers_and_results(exam, enrolment):
    papers = list(
        ExamPaper.objects.filter(exam=exam, class_section_id=enrolment.class_section_id, is_active=True)
        .select_related("subject").order_by("subject__name")
    )
    results = {
        r.paper_id: r
        for r in ExamResult.objects.filter(paper__in=papers, enrolment=enrolment).select_related("paper")
    }
    return papers, results


def _cell_state(result):
    if result is None:
        return "Not recorded"
    if not result.was_present:
        return "Absent"
    if result.marks_obtained is None:
        return "Pending"
    return None


def _term_figures(exam, enrolment, scale=None):
    """Per-subject percentages and the aggregate for one exam."""
    papers, results = _papers_and_results(exam, enrolment)
    subjects = {}
    obtained = possible = Decimal("0")
    for paper in papers:
        result = results.get(paper.id)
        state = _cell_state(result)
        pct = None
        if state is None:
            pct = result.marks_obtained / paper.full_marks * Decimal("100")
            obtained += result.marks_obtained
            possible += paper.full_marks
        subjects[paper.subject.name] = {"paper": paper, "result": result, "state": state, "pct": pct}
    overall = obtained / possible * Decimal("100") if possible else None
    return subjects, overall


def _common(card):
    from apps.schoolsettings.models import School

    enrolment = card.enrolment
    school = School.load()
    teacher = (
        ClassTeacher.objects.filter(
            academic_year_id=card.academic_year_id, class_section_id=enrolment.class_section_id, is_primary=True
        ).select_related("teacher").first()
    )
    return {
        "layout": f"{card.level}-{card.kind}",
        "school": {"name": school.name, "motto": school.motto},
        "learner": {"name": enrolment.learner.full_name, "admission_no": enrolment.learner.admission_no},
        "class_section": str(enrolment.class_section),
        "class_teacher": teacher.teacher.full_name if teacher else "",
        "academic_year": card.academic_year.name,
        "notes": card.notes,
        "class_teacher_comment": card.class_teacher_comment,
        "headteacher_comment": card.headteacher_comment,
        "next_term_begins": _display_date(card.next_term_begins),
        "rounding": "one decimal place, half up",
    }


def _attendance(enrolment, date_from, date_to):
    from apps.attendance.services.attendance_service import learner_attendance_summary

    summary = learner_attendance_summary(enrolment=enrolment, date_from=date_from, date_to=date_to)
    if not summary["days_counted"]:
        return None
    return {"present": summary["days_present"], "counted": summary["days_counted"]}


def _overall(pct, scale=None):
    band = grade_for(_round(pct), scale) if pct is not None else None
    return {
        "percentage": _num(_round(pct)) if pct is not None else None,
        "grade": band.name if band else None,
        "grade_description": band.description if band else None,
    }


def build_snapshot(card) -> dict:
    """Everything the report shows, computed now from the records."""
    snap = _common(card)
    enrolment = card.enrolment
    flagged = False
    if card.kind == ReportCard.Kind.TERM:
        exam = card.exam
        subjects, overall = _term_figures(exam, enrolment)
        rows = []
        for name, item in subjects.items():
            band = grade_for(_round(item["pct"])) if item["pct"] is not None else None
            if item["state"]:
                flagged = True
                cells = [item["state"], _num(item["paper"].full_marks), "—", "—"]
            else:
                cells = [_num(item["result"].marks_obtained), _num(item["paper"].full_marks),
                         _pct(item["pct"]), band.name if band else "—"]
            rows.append({"subject": name, "cells": cells})
        term = exam.term
        snap.update(
            period=term.name if term else exam.name,
            columns=["Mark", "Out of", "Score", "Grade"],
            rows=rows,
            results_label=exam.name,
            overall=_overall(overall),
            attendance=_attendance(enrolment, term.start_date if term else card.academic_year.start_date,
                                   term.end_date if term else card.academic_year.end_date),
            sources=[{"exam": exam.id, "name": exam.name}],
        )
    else:
        exams = _ordered_annual_exams(card.annual_exams.select_related("term"), card.academic_year)
        per_exam = [_term_figures(exam, enrolment) for exam in exams]
        names = sorted({name for subjects, _ in per_exam for name in subjects})
        rows = []
        for name in names:
            cells, values = [], []
            for subjects, _ in per_exam:
                item = subjects.get(name)
                if item is None:
                    cells.append("—")
                elif item["state"]:
                    flagged = True
                    cells.append(item["state"])
                else:
                    cells.append(_pct(item["pct"]))
                    values.append(item["pct"])
            annual = sum(values) / len(values) if values else None
            band = grade_for(_round(annual)) if annual is not None else None
            cells += [_pct(annual), band.name if band else "—"]
            rows.append({"subject": name, "cells": cells})
        term_overalls = [overall for _, overall in per_exam if overall is not None]
        overall = sum(term_overalls) / len(term_overalls) if term_overalls else None
        snap.update(
            period="Full year",
            columns=[exam.term.name for exam in exams] + ["Annual", "Grade"],
            rows=rows,
            results_label="Each term weighted equally",
            overall=_overall(overall),
            attendance=_attendance(enrolment, card.academic_year.start_date, card.academic_year.end_date),
            policy=ANNUAL_POLICY,
            sources=[{"exam": e.id, "name": e.name, "term": e.term.name} for e in exams],
        )
    if flagged:
        snap["legend"] = LEGEND
    if card.kind == ReportCard.Kind.ANNUAL:
        snap["legend"] = f"{snap.get('legend', '')} {ANNUAL_POLICY}".strip()
    return snap


# --------------------------------------------------------------------- render


def render(card) -> Rendered:
    """Drafts are drawn live; published and superseded reports from their frozen pages."""
    if card.status != ReportCard.Status.DRAFT:
        return Rendered(pages=list(card.pages))
    layout = layout_for(card.level, card.kind)
    note = (f"Prepared {_display_date(timezone.localdate())}. "
            "Results and comments may change before publication.")
    return render_report(layout, build_snapshot(card), state="draft", footer_note=note)


def _sha256(pages) -> str:
    digest = hashlib.sha256()
    for page in pages:
        digest.update(page.encode("utf-8"))
    return digest.hexdigest()


# ------------------------------------------------------------------- workflow


def _require_draft(card):
    if card.status != ReportCard.Status.DRAFT:
        raise ExaminationError(
            "report_not_draft", "Only a draft can be changed. Use a correction for a published report."
        )


@transaction.atomic
def prepare(*, enrolment, kind, level, exam=None, exams=None, user=None) -> tuple[ReportCard, bool]:
    """
    Create the learner's draft, or return the one that already exists.
    Returns (card, created).
    """
    if kind == ReportCard.Kind.TERM:
        if exam is None:
            raise ExaminationError("term_needs_exam", "Choose the exam this term report is drawn from.")
        _check_exam(exam, enrolment)
        lookup = {"enrolment": enrolment, "kind": kind, "exam": exam}
    elif kind == ReportCard.Kind.ANNUAL:
        exams = _ordered_annual_exams(exams or [], enrolment.academic_year)
        lookup = {"enrolment": enrolment, "kind": kind, "academic_year_id": enrolment.academic_year_id}
    else:
        raise ExaminationError("unknown_kind", "A report is either a term or an annual report.")
    if level not in ReportCard.Level.values:
        raise ExaminationError("unknown_level", "Choose the primary or the secondary layout.")

    existing = ReportCard.objects.filter(**lookup, status=ReportCard.Status.DRAFT).first()
    if existing is not None:
        return existing, False
    if ReportCard.objects.filter(**lookup, status=ReportCard.Status.PUBLISHED).exists():
        raise ExaminationError(
            "report_already_published",
            f"{enrolment.learner.full_name}'s report is already published. Start a correction to change it.",
        )
    card = ReportCard.objects.create(
        enrolment=enrolment, academic_year_id=enrolment.academic_year_id, kind=kind, level=level,
        exam=exam if kind == ReportCard.Kind.TERM else None, created_by=user, updated_by=user,
    )
    if kind == ReportCard.Kind.ANNUAL:
        card.annual_exams.set(exams)
    return card, True


def prepare_class(*, class_section, academic_year, kind, level, exam=None, exams=None, user=None) -> dict:
    """Drafts for every active learner in a class, reporting each one it skipped."""
    enrolments = (
        Enrolment.objects.filter(academic_year=academic_year, class_section=class_section, is_active=True,
                                 learner__is_active=True)
        .select_related("learner", "academic_year").order_by("roll_no", "learner__last_name")
    )
    created, existing, skipped = 0, 0, []
    for enrolment in enrolments:
        try:
            _, was_created = prepare(enrolment=enrolment, kind=kind, level=level, exam=exam, exams=exams, user=user)
        except ExaminationError as exc:
            if exc.code in ("report_already_published",):
                skipped.append({"learner": enrolment.learner.full_name, "code": exc.code, "reason": exc.message})
                continue
            raise
        created += was_created
        existing += not was_created
    return {"created": created, "existing": existing, "skipped": skipped}


@transaction.atomic
def update_draft(card, *, user=None, **fields) -> ReportCard:
    card = ReportCard.objects.select_for_update().get(pk=card.pk)
    _require_draft(card)
    allowed = {"notes", "class_teacher_comment", "headteacher_comment", "next_term_begins", "level"}
    for key, value in fields.items():
        if key not in allowed:
            continue
        if isinstance(value, str):
            value = value.strip()
            if len(value) > TEXT_LIMIT:
                raise ExaminationError("text_too_long", f"Keep each comment under {TEXT_LIMIT} characters.")
        if key == "level" and value not in ReportCard.Level.values:
            raise ExaminationError("unknown_level", "Choose the primary or the secondary layout.")
        setattr(card, key, value)
    card.updated_by = user
    card.save()
    return card


@transaction.atomic
def publish(card, *, user=None, today=None) -> ReportCard:
    """BR-EXM-011. Freeze the values and the drawn pages."""
    card = ReportCard.objects.select_for_update().get(pk=card.pk)
    _require_draft(card)
    if card.kind == ReportCard.Kind.TERM:
        _check_exam(card.exam, card.enrolment)
    today = today or timezone.localdate()
    snapshot = build_snapshot(card)
    version_note = f"Version {card.version}" + (" (correction)" if card.supersedes_id else "")
    rendered = render_report(
        layout_for(card.level, card.kind), snapshot, state="published",
        footer_note=f"Published {_display_date(today)}  •  {version_note}  •  Ref RC-{card.pk:06d}",
    )
    if card.supersedes_id:
        # BR-EXM-012: the earlier version stays on record, marked superseded.
        ReportCard.objects.filter(pk=card.supersedes_id).update(
            status=ReportCard.Status.SUPERSEDED, updated_by=user
        )
    card.snapshot = snapshot
    card.pages = rendered.pages
    card.artwork_sha256 = _sha256(rendered.pages)
    card.layout_revision = LAYOUT_REVISION
    card.status = ReportCard.Status.PUBLISHED
    card.published_on = today
    card.published_by = user
    card.updated_by = user
    card.save()
    return card


@transaction.atomic
def start_correction(card, *, reason, user=None) -> ReportCard:
    """BR-EXM-012. A new draft version; the published report stands until it is replaced."""
    card = ReportCard.objects.select_for_update().get(pk=card.pk)
    if card.status != ReportCard.Status.PUBLISHED:
        raise ExaminationError("report_not_published", "Only a published report can be corrected.")
    reason = (reason or "").strip()
    if not reason:
        raise ExaminationError("reason_required", "Say why the report is being corrected.")
    if ReportCard.objects.filter(supersedes=card).exists():
        raise ExaminationError("correction_exists", "A correction of this report is already in progress.")
    draft = ReportCard.objects.create(
        enrolment=card.enrolment, academic_year=card.academic_year, kind=card.kind, level=card.level,
        exam=card.exam, version=card.version + 1, supersedes=card, correction_reason=reason[:400],
        notes=card.notes, class_teacher_comment=card.class_teacher_comment,
        headteacher_comment=card.headteacher_comment, next_term_begins=card.next_term_begins,
        created_by=user, updated_by=user,
    )
    if card.kind == ReportCard.Kind.ANNUAL:
        draft.annual_exams.set(card.annual_exams.all())
    return draft


def sample_pages(layout_key: str) -> Rendered:
    """A catalogue preview with plainly fictional values, marked SAMPLE."""
    from apps.examinations.reportcards import REPORT_LAYOUTS
    from apps.schoolsettings.models import School

    layout = REPORT_LAYOUTS[layout_key]
    annual = layout.kind == "annual"
    rows = [
        {"subject": name, "cells": (["70%", "72%", "74%", "72%", "B"] if annual else ["36", "50", "72%", "B"])}
        for name in ("Subject one", "Subject two", "Subject three")
    ]
    snap = {
        "school": {"name": School.load().name, "motto": ""},
        "learner": {"name": "Sample Recipient", "admission_no": "SAMPLE"},
        "class_section": "Class", "class_teacher": "", "academic_year": "Year",
        "period": "Full year" if annual else "Term",
        "columns": (["Term 1", "Term 2", "Term 3", "Annual", "Grade"] if annual else ["Mark", "Out of", "Score", "Grade"]),
        "rows": rows, "results_label": "Sample values",
        "overall": {"percentage": "72", "grade": "B", "grade_description": ""},
        "attendance": None, "notes": "", "class_teacher_comment": "", "headteacher_comment": "",
    }
    return render_report(layout, snap, state="sample", footer_note="Sample values only.")


__all__ = [
    "Exam", "build_snapshot", "prepare", "prepare_class", "publish", "render", "sample_pages",
    "start_correction", "update_draft",
]
