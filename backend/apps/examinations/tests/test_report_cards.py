"""
Report cards in the design pack's layouts: computation, rendering, the
draft -> published -> corrected workflow, and access (BR-EXM-010 … 016).
"""

import re
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.academics.models import ClassTeacher, Subject
from apps.accounts.models import Role, User
from apps.examinations.models import Exam, ExamPaper, ExamResult, ReportCard
from apps.examinations.reportcards import REPORT_LAYOUTS, layout_for
from apps.examinations.reportcards.render import render_report
from apps.examinations.services import report_card_service as svc
from apps.examinations.services.marks_service import ExaminationError
from apps.schoolsettings.models import AcademicTerm

pytestmark = pytest.mark.django_db


def _result(paper, enrolment, marks=None, present=True):
    return ExamResult.objects.create(
        paper=paper, enrolment=enrolment,
        marks_obtained=None if marks is None else Decimal(str(marks)), was_present=present,
    )


def _texts(svg):
    return re.findall(r">([^<>]+)</text>", svg)


@pytest.fixture
def published(exam):
    exam.is_published = True
    exam.save()
    return exam


@pytest.fixture
def science(db):
    return Subject.objects.create(name="SCIENCE", code="SCI")


@pytest.fixture
def marked(published, paper, paper_out_of_50, enrolments, scale):
    """Learner 1: 72/100 in maths, 45/50 in English."""
    _result(paper, enrolments[0], 72)
    _result(paper_out_of_50, enrolments[0], 45)
    return enrolments[0]


@pytest.fixture
def term2(year):
    return AcademicTerm.objects.create(
        year=year, name="Term 2", sequence=2, start_date=date(2026, 5, 4), end_date=date(2026, 8, 6)
    )


@pytest.fixture
def exam2(year, term2, grade4, maths, english):
    exam = Exam.objects.create(academic_year=year, term=term2, name="End of Term 2", is_published=True)
    ExamPaper.objects.create(exam=exam, class_section=grade4, subject=maths)
    ExamPaper.objects.create(exam=exam, class_section=grade4, subject=english)
    return exam


def _term_card(enrolment, exam, level="secondary"):
    card, _ = svc.prepare(enrolment=enrolment, kind="term", level=level, exam=exam)
    return card


# ------------------------------------------------------------------ computing


def test_term_scores_use_each_papers_own_full_mark(marked, published):
    snap = svc.build_snapshot(_term_card(marked, published))
    rows = {r["subject"]: r["cells"] for r in snap["rows"]}
    assert rows["MATHEMATICS"] == ["72", "100", "72%", "B"]
    assert rows["ENGLISH"] == ["45", "50", "90%", "A"]
    # (72 + 45) / (100 + 50) = 78%
    assert snap["overall"] == {"percentage": "78", "grade": "B", "grade_description": "Very good"}
    assert "legend" not in snap


def test_absent_missing_and_pending_are_shown_not_counted_as_zero(published, paper, paper_out_of_50,
                                                                  enrolments, scale, science, grade4):
    third = ExamPaper.objects.create(exam=published, class_section=grade4, subject=science)
    learner = enrolments[1]
    _result(paper, learner, 60)
    _result(paper_out_of_50, learner, present=False)  # absent
    # science: no result at all
    snap = svc.build_snapshot(_term_card(learner, published))
    rows = {r["subject"]: r["cells"] for r in snap["rows"]}
    assert rows["ENGLISH"][0] == "Absent"
    assert rows["SCIENCE"][0] == "Not recorded"
    assert snap["overall"]["percentage"] == "60", "only the paper with a mark counts"
    assert "None of these counts as zero" in snap["legend"]
    assert third.pk


def test_a_real_zero_is_counted(published, paper, paper_out_of_50, enrolments, scale):
    _result(paper, enrolments[2], 0)
    _result(paper_out_of_50, enrolments[2], 50)
    snap = svc.build_snapshot(_term_card(enrolments[2], published))
    assert snap["overall"]["percentage"] == "33.3"  # 50 / 150, rounded half up


def test_an_unpublished_exam_cannot_be_reported(exam, enrolments):
    with pytest.raises(ExaminationError) as exc:
        svc.prepare(enrolment=enrolments[0], kind="term", level="primary", exam=exam)
    assert exc.value.code == "exam_not_published"


def test_annual_weights_terms_equally_and_skips_terms_without_results(marked, published, exam2, scale):
    maths2 = exam2.papers.get(subject__name="MATHEMATICS")
    _result(maths2, marked, 90)  # English term 2 not recorded
    card, _ = svc.prepare(enrolment=marked, kind="annual", level="primary", exams=[exam2, published])
    snap = svc.build_snapshot(card)
    assert snap["columns"] == ["Term 1", "Term 2", "Annual", "Grade"]
    rows = {r["subject"]: r["cells"] for r in snap["rows"]}
    assert rows["MATHEMATICS"] == ["72%", "90%", "81%", "A"]
    assert rows["ENGLISH"] == ["90%", "Not recorded", "90%", "A"]
    # term overall 78% and 90% -> 84%
    assert snap["overall"]["percentage"] == "84"
    assert "each term weighted equally" in snap["legend"]


def test_annual_needs_one_published_exam_per_term(marked, published, year, term):
    other = Exam.objects.create(academic_year=year, term=term, name="Mid Term 1", is_published=True)
    with pytest.raises(ExaminationError) as exc:
        svc.prepare(enrolment=marked, kind="annual", level="primary", exams=[published, other])
    assert exc.value.code == "duplicate_term"


# ------------------------------------------------------------------ rendering


def test_draft_pages_are_marked_and_show_gaps(marked, published):
    pages = svc.render(_term_card(marked, published)).pages
    texts = _texts(pages[0])
    assert "DRAFT" in texts and "DRAFT / NOT AN OFFICIAL SCHOOL RECORD" in texts
    assert "Not yet written." in texts
    assert "Learner1 Test" in texts


def test_many_subjects_paginate_with_a_repeated_table_header():
    snap = {
        "school": {"name": "School", "motto": ""}, "learner": {"name": "A Learner", "admission_no": "X1"},
        "class_section": "Form 1 A", "class_teacher": "", "academic_year": "2026", "period": "Term 1",
        "columns": ["Mark", "Out of", "Score", "Grade"],
        "rows": [{"subject": f"Subject {i}", "cells": ["50", "100", "50%", "D"]} for i in range(40)],
        "overall": {"percentage": "50", "grade": "D", "grade_description": ""}, "attendance": None,
        "notes": "", "class_teacher_comment": "", "headteacher_comment": "",
    }
    pages = render_report(layout_for("secondary", "term"), snap, state="published").pages
    assert len(pages) >= 2
    assert "Subject" in _texts(pages[1]) and any("continued" in t for t in _texts(pages[1]))
    printed = [t for p in pages for t in _texts(p) if t.startswith("Subject ")]
    assert printed == [f"Subject {i}" for i in range(40)], "every row printed once, in order"
    assert f"Page {len(pages)} of {len(pages)}" in _texts(pages[-1])


def test_long_and_hostile_text_is_wrapped_and_escaped():
    snap = {
        "school": {"name": "A & B <School>", "motto": ""}, "learner": {"name": "<script>x</script>", "admission_no": "1"},
        "class_section": "C", "class_teacher": "", "academic_year": "2026", "period": "T1",
        "columns": ["Mark", "Out of", "Score", "Grade"], "rows": [],
        "overall": {"percentage": None, "grade": None}, "attendance": None,
        "notes": "x" * 400, "class_teacher_comment": "word " * 300, "headteacher_comment": "",
    }
    pages = render_report(layout_for("primary", "term"), snap, state="draft").pages
    svg = "".join(pages)
    assert "<script>" not in svg and "&lt;script&gt;" in svg and "A &amp; B &lt;School&gt;" in svg
    assert "No results have been recorded." in svg
    longest = max(len(t) for p in pages for t in _texts(p))
    assert longest < 150, "the 400-character word was broken across lines"


@pytest.mark.parametrize("key", sorted(REPORT_LAYOUTS))
def test_every_layout_has_a_sample(key):
    page = svc.sample_pages(key).pages[0]
    assert "SAMPLE / NOT AN OFFICIAL SCHOOL RECORD" in page and 'height="297mm"' in page


# ------------------------------------------------------------------- workflow


def test_publishing_freezes_values_and_pages(marked, published, paper):
    card = _term_card(marked, published)
    svc.update_draft(card, class_teacher_comment="Good term.")
    card = svc.publish(card, today=date(2026, 4, 2))
    assert card.status == "published" and len(card.artwork_sha256) == 64
    frozen = list(card.pages)
    assert "OFFICIAL SCHOOL RECORD" in _texts(frozen[0]) and "DRAFT" not in _texts(frozen[0])

    ExamResult.objects.filter(paper=paper, enrolment=marked).update(marks_obtained=Decimal("10"))
    card.refresh_from_db()
    assert svc.render(card).pages == frozen, "a later mark change cannot restate it"
    with pytest.raises(ExaminationError) as exc:
        svc.update_draft(card, class_teacher_comment="Changed")
    assert exc.value.code == "report_not_draft"


def test_preparing_again_returns_the_same_draft_and_refuses_after_publication(marked, published):
    a, created_a = svc.prepare(enrolment=marked, kind="term", level="primary", exam=published)
    b, created_b = svc.prepare(enrolment=marked, kind="term", level="primary", exam=published)
    assert a.pk == b.pk and created_a and not created_b
    svc.publish(a)
    with pytest.raises(ExaminationError) as exc:
        svc.prepare(enrolment=marked, kind="term", level="primary", exam=published)
    assert exc.value.code == "report_already_published"


def test_a_correction_supersedes_only_when_published(marked, published):
    original = svc.publish(_term_card(marked, published))
    with pytest.raises(ExaminationError):
        svc.start_correction(original, reason="  ")
    draft = svc.start_correction(original, reason="English mark entered wrongly")
    assert draft.version == 2 and draft.status == "draft"
    original.refresh_from_db()
    assert original.status == "published", "the family's copy stands until replaced"
    with pytest.raises(ExaminationError) as exc:
        svc.start_correction(original, reason="again")
    assert exc.value.code == "correction_exists"

    svc.publish(draft)
    original.refresh_from_db()
    assert original.status == "superseded" and original.pages, "kept on record"


def test_prepare_class_creates_drafts_and_reports_skips(published, paper, enrolments, grade4, year):
    first = svc.publish(_term_card(enrolments[0], published))
    result = svc.prepare_class(class_section=grade4, academic_year=year, kind="term", level="primary",
                               exam=published)
    assert result["created"] == 2 and result["existing"] == 0
    assert [s["code"] for s in result["skipped"]] == ["report_already_published"]
    again = svc.prepare_class(class_section=grade4, academic_year=year, kind="term", level="primary",
                              exam=published)
    assert again["created"] == 0 and again["existing"] == 2
    assert first.pk


# ------------------------------------------------------------------------ API


def test_admin_flow_through_the_api(admin_client, marked, published):
    base = reverse("v1:examinations:report-card-doc-list")
    r = admin_client.post(f"{base}prepare/", {"kind": "term", "level": "secondary", "exam": published.pk,
                                              "enrolment": marked.pk}, format="json")
    assert r.status_code == 201, r.data
    card_id = r.data["report_card"]["id"]
    detail = reverse("v1:examinations:report-card-doc-detail", args=[card_id])

    r = admin_client.patch(detail, {"notes": "Revise weekly.", "status": "published"}, format="json")
    assert r.status_code == 200 and r.data["notes"] == "Revise weekly." and r.data["status"] == "draft"

    pages = admin_client.get(f"{detail}pages/")
    assert pages.status_code == 200 and pages.data["status"] == "draft" and pages.data["pages"]

    r = admin_client.post(f"{detail}publish/")
    assert r.status_code == 200 and r.data["status"] == "published"
    assert admin_client.patch(detail, {"notes": "x"}, format="json").status_code == 409
    assert admin_client.delete(detail).status_code == 409

    r = admin_client.post(f"{detail}correct/", {"reason": "Typo in comment"}, format="json")
    assert r.status_code == 201 and r.data["version"] == 2


def test_teachers_see_only_their_own_class_and_cannot_publish(teacher_client, marked, published, year, grade4):
    card = _term_card(marked, published)
    base = reverse("v1:examinations:report-card-doc-list")
    assert teacher_client.get(base).data["count"] == 0

    teacher = User.objects.get(username="tch")
    ClassTeacher.objects.create(academic_year=year, class_section=grade4, teacher=teacher)
    listing = teacher_client.get(base)
    assert listing.data["count"] == 1
    detail = reverse("v1:examinations:report-card-doc-detail", args=[card.pk])
    assert teacher_client.get(f"{detail}pages/").status_code == 200
    assert teacher_client.post(f"{detail}publish/").status_code == 403
    assert teacher_client.post(f"{base}prepare/", {"kind": "term", "level": "primary", "exam": published.pk,
                                                   "enrolment": marked.pk}, format="json").status_code == 403


def test_layouts_endpoint_lists_four_samples(admin_client):
    r = admin_client.get(reverse("v1:examinations:report-card-doc-layouts"))
    assert r.status_code == 200 and len(r.data) == 4
    assert all("SAMPLE" in row["sample"] for row in r.data)


def test_no_access_without_a_grant(db, seeded, marked, published):
    from rest_framework.test import APIClient

    user = User.objects.create_user(username="cash", password="x")
    user.roles.add(Role.objects.get(code="cashier"))
    client = APIClient()
    client.force_authenticate(user=user)
    assert client.get(reverse("v1:examinations:report-card-doc-list")).status_code == 403
    assert ReportCard.objects.count() == 0
