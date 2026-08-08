"""Enrolment and promotion — BR-LRN-006, 011, 013, 014, 015."""

import pytest
from django.db.utils import IntegrityError

from apps.learners.models import Enrolment, Learner
from apps.learners.services import admission_service, enrolment_service


def make_learner(name, admission_no):
    return Learner.objects.create(
        admission_no=admission_no, first_name=name, last_name="Test", gender="male"
    )


# ------------------------------------------------------------ BR-LRN-006/011


@pytest.mark.django_db
def test_enrol_places_a_learner_in_a_class_for_a_year(learner, year, grade4):
    enrolment = enrolment_service.enrol(
        learner=learner, academic_year=year, class_section=grade4, roll_no="01"
    )
    assert enrolment.class_section == grade4
    assert enrolment.academic_year == year


@pytest.mark.django_db
def test_a_learner_is_enrolled_once_per_year(learner, year, grade4, grade5):
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    with pytest.raises(enrolment_service.EnrolmentError) as exc:
        enrolment_service.enrol(
            learner=learner, academic_year=year, class_section=grade5
        )
    assert exc.value.code == "already_enrolled"


@pytest.mark.django_db
def test_enrolment_uniqueness_is_enforced_by_the_database(learner, year, grade4, grade5):
    Enrolment.objects.create(learner=learner, academic_year=year, class_section=grade4)
    with pytest.raises(IntegrityError):
        Enrolment.objects.create(
            learner=learner, academic_year=year, class_section=grade5
        )


@pytest.mark.django_db
def test_inactive_learners_cannot_be_enrolled(learner, year, grade4):
    admission_service.set_learner_active(learner=learner, is_active=False)
    with pytest.raises(enrolment_service.EnrolmentError) as exc:
        enrolment_service.enrol(
            learner=learner, academic_year=year, class_section=grade4
        )
    assert exc.value.code == "learner_inactive"


@pytest.mark.django_db
def test_roll_numbers_are_unique_within_a_class_and_year(year, grade4, seeded):
    a = make_learner("A", "ADM-A")
    b = make_learner("B", "ADM-B")
    enrolment_service.enrol(learner=a, academic_year=year, class_section=grade4, roll_no="01")
    with pytest.raises(IntegrityError):
        Enrolment.objects.create(
            learner=b, academic_year=year, class_section=grade4, roll_no="01"
        )


@pytest.mark.django_db
def test_blank_roll_numbers_do_not_collide(year, grade4, seeded):
    a = make_learner("A", "ADM-A")
    b = make_learner("B", "ADM-B")
    enrolment_service.enrol(learner=a, academic_year=year, class_section=grade4)
    enrolment_service.enrol(learner=b, academic_year=year, class_section=grade4)
    assert Enrolment.objects.filter(roll_no="").count() == 2


# ------------------------------------------------------------------ transfer


@pytest.mark.django_db
def test_transfer_moves_a_learner_within_the_same_year(learner, year, grade4, grade5):
    enrolment = enrolment_service.enrol(
        learner=learner, academic_year=year, class_section=grade4
    )
    enrolment_service.transfer(enrolment=enrolment, class_section=grade5)
    enrolment.refresh_from_db()
    assert enrolment.class_section == grade5
    # Still one enrolment — a transfer corrects placement, it does not add one.
    assert Enrolment.objects.filter(learner=learner, academic_year=year).count() == 1


# ---------------------------------------------------------- BR-LRN-013/14/15


@pytest.mark.django_db
def test_promotion_creates_next_year_and_preserves_history(
    learner, year, next_year, grade4, grade5
):
    """
    BR-LRN-013 (Improve) — the most consequential rule in this module.

    Legacy promoted by UPDATING `student_session` in place, which destroyed the
    previous year's placement: last year's class lists, and every report that
    joined through them, silently changed. Here promotion only INSERTS.
    """
    enrolment_service.enrol(
        learner=learner, academic_year=year, class_section=grade4, roll_no="07"
    )

    result = enrolment_service.promote(
        from_year=year, to_year=next_year, mapping={str(grade4.id): grade5.id}
    )

    assert result["promoted"] == 1
    # Last year's record is untouched — this is the whole point.
    old = Enrolment.objects.get(learner=learner, academic_year=year)
    assert old.class_section == grade4
    new = Enrolment.objects.get(learner=learner, academic_year=next_year)
    assert new.class_section == grade5
    assert new.roll_no == "07"


@pytest.mark.django_db
def test_promotion_is_idempotent(learner, year, next_year, grade4, grade5):
    """BR-LRN-015: re-running a promotion must not duplicate enrolments."""
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    mapping = {str(grade4.id): grade5.id}

    first = enrolment_service.promote(from_year=year, to_year=next_year, mapping=mapping)
    second = enrolment_service.promote(from_year=year, to_year=next_year, mapping=mapping)

    assert first["promoted"] == 1
    assert second["promoted"] == 0
    assert second["skipped_details"][0]["reason"] == "already_enrolled"
    assert Enrolment.objects.filter(learner=learner).count() == 2


@pytest.mark.django_db
def test_unmapped_classes_are_left_alone(learner, year, next_year, grade4):
    """A final-year group with no target simply is not promoted."""
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    result = enrolment_service.promote(
        from_year=year, to_year=next_year, mapping={"99999": 88888}
    )
    assert result["promoted"] == 0
    assert result["skipped_details"][0]["reason"] == "no_mapping"
    assert not Enrolment.objects.filter(academic_year=next_year).exists()


@pytest.mark.django_db
def test_inactive_learners_are_not_promoted(learner, year, next_year, grade4, grade5):
    """BR-LRN-014."""
    enrolment_service.enrol(learner=learner, academic_year=year, class_section=grade4)
    admission_service.set_learner_active(learner=learner, is_active=False)

    result = enrolment_service.promote(
        from_year=year, to_year=next_year, mapping={str(grade4.id): grade5.id}
    )
    assert result["promoted"] == 0
    assert result["skipped_details"][0]["reason"] == "inactive"


@pytest.mark.django_db
def test_promotion_can_be_limited_to_selected_learners(
    year, next_year, grade4, grade5, seeded
):
    a = make_learner("A", "ADM-A")
    b = make_learner("B", "ADM-B")
    enrolment_service.enrol(learner=a, academic_year=year, class_section=grade4)
    enrolment_service.enrol(learner=b, academic_year=year, class_section=grade4)

    result = enrolment_service.promote(
        from_year=year,
        to_year=next_year,
        mapping={str(grade4.id): grade5.id},
        learner_ids=[a.id],
    )
    assert result["promoted"] == 1
    assert Enrolment.objects.filter(academic_year=next_year, learner=b).count() == 0


@pytest.mark.django_db
def test_promotion_refuses_the_same_year(learner, year, grade4, grade5):
    with pytest.raises(enrolment_service.EnrolmentError) as exc:
        enrolment_service.promote(
            from_year=year, to_year=year, mapping={str(grade4.id): grade5.id}
        )
    assert exc.value.code == "same_year"


@pytest.mark.django_db
def test_class_register_is_ordered(year, grade4, seeded):
    a = make_learner("Zoe", "ADM-Z")
    b = make_learner("Adam", "ADM-A")
    enrolment_service.enrol(learner=a, academic_year=year, class_section=grade4, roll_no="01")
    enrolment_service.enrol(learner=b, academic_year=year, class_section=grade4, roll_no="02")

    register = list(
        enrolment_service.class_register(academic_year=year, class_section=grade4)
    )
    assert [e.roll_no for e in register] == ["01", "02"]
