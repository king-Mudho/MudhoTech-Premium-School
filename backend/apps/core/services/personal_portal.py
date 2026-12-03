"""Read-only school information scoped to the signed-in learner or guardian."""
from apps.attendance.models import LearnerAttendance
from apps.examinations.models import ExamResult
from apps.homework.models import Homework, HomeworkEvaluation, HomeworkSubmission
from apps.learners.models import Enrolment, Learner
from django.utils import timezone


def linked_learners(user):
    if user.user_type == "learner":
        learners = Learner.objects.filter(user=user, is_active=True)
    elif user.user_type == "guardian":
        learners = Learner.objects.filter(guardians__user=user, guardians__is_active=True, is_active=True).distinct()
    else:
        return None
    return learners


def own_submission(user, learner, submission):
    """Show submitted content only to its learner, not linked guardians."""
    if not submission or user.user_type != "learner" or learner.user_id != user.pk:
        return None
    return {"id": submission.pk, "answer": submission.answer,
            "has_attachment": bool(submission.attachment),
            "submitted_at": submission.created_at.isoformat()}


def personal_portal(user):
    learners = linked_learners(user)
    if learners is None:
        return None

    children = []
    for learner in learners.order_by("last_name", "first_name"):
        enrolment = (Enrolment.objects.filter(learner=learner, is_active=True, academic_year__is_current=True)
                     .select_related("academic_year", "class_section__class_level", "class_section__section").first())
        entry = {"id": learner.id, "name": learner.full_name, "admission_no": learner.admission_no,
                 "class_name": str(enrolment.class_section) if enrolment else None,
                 "year": enrolment.academic_year.name if enrolment else None,
                 "homework": [], "attendance": [], "results": []}
        if enrolment:
            assignments = Homework.objects.filter(academic_year=enrolment.academic_year, class_section=enrolment.class_section, is_active=True, assigned_on__lte=timezone.localdate()).select_related("subject").order_by("-assigned_on", "-id")[:10]
            evaluations = {e.homework_id: e for e in HomeworkEvaluation.objects.filter(enrolment=enrolment, homework__in=assignments)}
            submissions = {item.homework_id: item for item in HomeworkSubmission.objects.filter(enrolment=enrolment, homework__in=assignments)}
            entry["homework"] = [{"id": h.id, "has_attachment": bool(h.attachment), "title": h.title, "subject": h.subject.name, "instructions": h.description,
                                  "due_on": h.due_on.isoformat(), "submitted": h.id in submissions,
                                  "own_submission": own_submission(user, learner, submissions.get(h.id)),
                                  "status": evaluations[h.id].get_status_display() if h.id in evaluations else None}
                                 for h in assignments]
            marks = LearnerAttendance.objects.filter(enrolment=enrolment).select_related("attendance_type").order_by("-date")[:10]
            entry["attendance"] = [{"date": mark.date.isoformat(), "status": mark.attendance_type.name} for mark in marks]
            results = (ExamResult.objects.filter(enrolment=enrolment, paper__class_section=enrolment.class_section,
                       paper__exam__academic_year=enrolment.academic_year, paper__exam__is_published=True,
                       paper__exam__is_active=True, paper__is_active=True)
                       .select_related("paper__subject", "paper__exam").order_by("-paper__exam__academic_year__start_date", "-id")[:10])
            entry["results"] = [{"exam": result.paper.exam.name, "subject": result.paper.subject.name,
                                 "mark": str(result.marks_obtained) if result.marks_obtained is not None else None,
                                 "full_marks": str(result.paper.full_marks), "was_present": result.was_present} for result in results]
        children.append(entry)
    return {"learners": children}
