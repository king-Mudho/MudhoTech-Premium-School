"""
Allocating beds.

Legacy had no allocation record: a learner's room was `students.hostel_room_id`,
one integer overwritten on every move, and the two capacity fields it validated
on input were read by nothing.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.dormitory.models import RoomAllocation
from apps.dormitory.services import allocation_service
from apps.dormitory.services.allocation_service import DormitoryError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------- ★ capacity


def test_a_room_cannot_take_more_than_its_beds(
    rudo, anesu, girls_room, girls_house, year, db, seeded
):
    """
    ★ BR-DRM-001. `hostel_rooms.no_of_bed` was validated as required on four
    controllers and **consulted by none** — nothing stopped a fifth learner
    going into a four-bed room.
    """
    from apps.learners.models import Learner

    third = Learner.objects.create(
        admission_no="ADM00299", first_name="Tendai", last_name="Zulu",
        gender="female",
    )

    allocation_service.allocate(learner=rudo, room=girls_room, academic_year=year)
    allocation_service.allocate(learner=anesu, room=girls_room, academic_year=year)

    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=third, room=girls_room, academic_year=year)
    assert exc.value.code == "room_full"


def test_a_vacated_bed_becomes_free_again(rudo, anesu, girls_room, year):
    allocation = allocation_service.allocate(
        learner=rudo, room=girls_room, academic_year=year,
        allocated_on=date(2026, 1, 12),
    )
    allocation_service.allocate(learner=anesu, room=girls_room, academic_year=year)
    assert allocation_service.beds_free(girls_room) == 0

    allocation_service.vacate(allocation=allocation, vacated_on=date(2026, 6, 30))
    assert allocation_service.beds_free(girls_room) == 1


def test_the_house_intake_is_enforced(mixed_house, double, year, db, seeded):
    """
    ★ BR-DRM-006. `hostel.intake` was captured on four controllers and read by
    none. This house takes four.
    """
    from apps.dormitory.models import Room
    from apps.learners.models import Learner

    room = Room.objects.create(
        hostel=mixed_house, room_type=double, room_no="M1", bed_count=10
    )
    for i in range(4):
        allocation_service.allocate(
            learner=Learner.objects.create(
                admission_no=f"ADM0031{i}", first_name=f"L{i}", last_name="Test",
                gender="female",
            ),
            room=room,
            academic_year=year,
        )

    fifth = Learner.objects.create(
        admission_no="ADM00319", first_name="Fifth", last_name="Test", gender="male"
    )
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=fifth, room=room, academic_year=year)
    assert exc.value.code == "hostel_full"


def test_beds_taken_is_counted_not_stored(rudo, girls_room, year):
    """There is no occupancy counter to drift out of step with the truth."""
    assert allocation_service.beds_taken(girls_room) == 0
    allocation_service.allocate(learner=rudo, room=girls_room, academic_year=year)
    assert allocation_service.beds_taken(girls_room) == 1

    field_names = {f.name for f in girls_room._meta.get_fields()}
    assert "beds_taken" not in field_names
    assert "occupancy" not in field_names


# ------------------------------------------------------- ★ the hostel type


def test_a_girls_hostel_takes_girls(tapiwa, girls_room, year):
    """
    ★ BR-DRM-003. Legacy stored `Girls`/`Boys`/`Combine` in a `varchar(50)` from
    a hardcoded PHP array and **checked it against nothing**.
    """
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=tapiwa, room=girls_room, academic_year=year)
    assert exc.value.code == "hostel_type_mismatch"


def test_a_boys_hostel_takes_boys(rudo, boys_room, year):
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=rudo, room=boys_room, academic_year=year)
    assert exc.value.code == "hostel_type_mismatch"


def test_a_mixed_hostel_takes_anyone(rudo, tapiwa, mixed_house, double, year):
    from apps.dormitory.models import Room

    room = Room.objects.create(
        hostel=mixed_house, room_type=double, room_no="M1", bed_count=4
    )
    allocation_service.allocate(learner=rudo, room=room, academic_year=year)
    allocation_service.allocate(learner=tapiwa, room=room, academic_year=year)
    assert allocation_service.beds_taken(room) == 2


# ------------------------------------------------------------- allocation


def test_a_learner_has_one_bed(rudo, girls_room, girls_room_2, year):
    """BR-DRM-002."""
    allocation_service.allocate(learner=rudo, room=girls_room, academic_year=year)
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(
            learner=rudo, room=girls_room_2, academic_year=year
        )
    assert exc.value.code == "learner_already_boarded"


def test_an_inactive_room_takes_nobody(rudo, girls_room, year):
    girls_room.is_active = False
    girls_room.save(update_fields=["is_active"])
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=rudo, room=girls_room, academic_year=year)
    assert exc.value.code == "room_inactive"


def test_an_inactive_hostel_takes_nobody(rudo, girls_room, girls_house, year):
    girls_house.is_active = False
    girls_house.save(update_fields=["is_active"])
    with pytest.raises(DormitoryError) as exc:
        allocation_service.allocate(learner=rudo, room=girls_room, academic_year=year)
    assert exc.value.code == "hostel_inactive"


# ---------------------------------------------------------------- vacating


def test_vacating_keeps_the_record(boarded_rudo):
    """
    ★ BR-DRM-004. Legacy overwrote `students.hostel_room_id`, so having left a
    hostel and never having been in one looked identical.
    """
    allocation_service.vacate(
        allocation=boarded_rudo, vacated_on=date(2026, 6, 30), reason="Term ended"
    )
    boarded_rudo.refresh_from_db()

    assert boarded_rudo.vacated_on == date(2026, 6, 30)
    assert boarded_rudo.vacate_reason == "Term ended"
    assert not boarded_rudo.is_current
    # `allocated_on` is untouched — one column, one meaning.
    assert boarded_rudo.allocated_on == date(2026, 1, 12)


def test_a_bed_cannot_be_vacated_twice(boarded_rudo):
    allocation_service.vacate(allocation=boarded_rudo, vacated_on=date(2026, 6, 30))
    with pytest.raises(DormitoryError) as exc:
        allocation_service.vacate(allocation=boarded_rudo)
    assert exc.value.code == "already_vacated"


def test_a_bed_cannot_be_vacated_before_it_was_taken(boarded_rudo):
    with pytest.raises(DormitoryError) as exc:
        allocation_service.vacate(
            allocation=boarded_rudo, vacated_on=date(2026, 1, 1)
        )
    assert exc.value.code == "vacated_before_allocated"


# -------------------------------------------------------------- transfers


def test_transferring_moves_the_learner(boarded_rudo, rudo, girls_room_2, girls_room):
    """
    ★ BR-DRM-005. Legacy did this by overwriting the column, which destroyed the
    fact that the learner had ever been in the old room.
    """
    new = allocation_service.transfer(
        learner=rudo, to_room=girls_room_2, moved_on=date(2026, 5, 1)
    )
    boarded_rudo.refresh_from_db()

    assert boarded_rudo.vacated_on == date(2026, 5, 1)
    assert new.room_id == girls_room_2.pk
    assert new.allocated_on == date(2026, 5, 1)
    assert allocation_service.beds_taken(girls_room) == 0
    assert allocation_service.beds_taken(girls_room_2) == 1


def test_transferring_keeps_the_academic_year(boarded_rudo, rudo, girls_room_2, year):
    new = allocation_service.transfer(learner=rudo, to_room=girls_room_2)
    assert new.academic_year_id == year.pk


def test_a_learner_not_boarding_cannot_be_transferred(rudo, girls_room_2):
    with pytest.raises(DormitoryError) as exc:
        allocation_service.transfer(learner=rudo, to_room=girls_room_2)
    assert exc.value.code == "learner_not_boarded"


def test_transferring_to_the_same_room_is_refused(boarded_rudo, rudo, girls_room):
    with pytest.raises(DormitoryError) as exc:
        allocation_service.transfer(learner=rudo, to_room=girls_room)
    assert exc.value.code == "same_room"


def test_a_transfer_respects_the_hostel_type(boarded_rudo, rudo, boys_room):
    with pytest.raises(DormitoryError) as exc:
        allocation_service.transfer(learner=rudo, to_room=boys_room)
    assert exc.value.code == "hostel_type_mismatch"


# ------------------------------------------------------------------ history


def test_a_learner_keeps_a_bed_history(boarded_rudo, rudo, girls_room_2):
    """
    ★ Impossible in legacy: `students.hostel_room_id` held one room and was
    overwritten on every move, so nobody could say who was in a room last term.
    """
    allocation_service.transfer(
        learner=rudo, to_room=girls_room_2, moved_on=date(2026, 5, 1)
    )
    result = allocation_service.learner_history(learner=rudo)

    assert len(result["rows"]) == 2
    assert result["rows"][0]["room_no"] == "G1"
    assert result["rows"][0]["vacated_on"] == date(2026, 5, 1)
    assert result["rows"][0]["is_current"] is False
    assert result["rows"][1]["room_no"] == "G2"
    assert result["rows"][1]["is_current"] is True


def test_who_was_in_a_room_on_a_date(boarded_rudo, rudo, girls_room, girls_room_2):
    allocation_service.transfer(
        learner=rudo, to_room=girls_room_2, moved_on=date(2026, 5, 1)
    )
    assert allocation_service.beds_taken(girls_room, as_of=date(2026, 3, 1)) == 1
    assert allocation_service.beds_taken(girls_room, as_of=date(2026, 6, 1)) == 0
    assert allocation_service.beds_taken(girls_room_2, as_of=date(2026, 6, 1)) == 1


# ------------------------------------------------------------------ reports


def test_occupancy_shows_free_beds_and_expected_fees(boarded_rudo, girls_room):
    """
    Legacy had no occupancy report: `no_of_bed`, `intake` and
    `cost_per_bed float(10,2)` were all write-only.
    """
    result = allocation_service.occupancy()
    row = next(r for r in result["rows"] if r["room_no"] == "G1")

    assert row["beds"] == 2
    assert row["taken"] == 1
    assert row["free"] == 1
    assert row["is_full"] is False
    assert row["expected_fees"] == Decimal("250.0000")
    assert result["expected_fees"] == Decimal("250.0000")


def test_occupancy_can_show_only_rooms_with_a_bed(
    rudo, anesu, girls_room, girls_room_2, year
):
    allocation_service.allocate(learner=rudo, room=girls_room, academic_year=year)
    allocation_service.allocate(learner=anesu, room=girls_room, academic_year=year)

    result = allocation_service.occupancy(free_only=True)
    assert [r["room_no"] for r in result["rows"]] == ["G2"]


def test_the_boarder_roll_lists_who_is_in(boarded_rudo, girls_house):
    result = allocation_service.boarder_roll(hostel=girls_house)
    assert result["total_boarders"] == 1
    assert result["rows"][0]["admission_no"] == "ADM00201"
    assert result["rows"][0]["room_no"] == "G1"


def test_the_boarder_roll_drops_a_learner_who_left(boarded_rudo, girls_house):
    allocation_service.vacate(allocation=boarded_rudo, vacated_on=date(2026, 6, 30))
    assert allocation_service.boarder_roll(hostel=girls_house)["total_boarders"] == 0


def test_the_hostel_summary_flags_going_over_intake(
    mixed_house, double, year, db, seeded
):
    """`hostel.intake` was captured on four controllers and read by none."""
    from apps.dormitory.models import Room
    from apps.learners.models import Learner

    room = Room.objects.create(
        hostel=mixed_house, room_type=double, room_no="M1", bed_count=10
    )
    for i in range(4):
        allocation_service.allocate(
            learner=Learner.objects.create(
                admission_no=f"ADM0041{i}", first_name=f"M{i}", last_name="Test",
                gender="male",
            ),
            room=room,
            academic_year=year,
        )

    result = allocation_service.hostel_summary()
    row = next(r for r in result["rows"] if r["code"] == "MH")
    assert row["taken"] == 4
    assert row["intake"] == 4
    assert row["over_intake"] is False
    assert row["free"] == 6
