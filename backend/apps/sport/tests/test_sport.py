"""
Teams, squads and the fee for playing.

Legacy joined everything on `sportcode varchar(200)`, kept membership as two
strings and an `active int(11)`, and collected the fee through a copy of the
billing controller.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.sport.models import SportCharge, TeamMembership
from apps.sport.services import sport_service
from apps.sport.services.sport_service import SportError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------------ the fee


def test_the_fee_is_copied_when_a_learner_joins(tapiwa, u16_boys):
    """
    ★ BR-SPT-004. Legacy had no fee on a team at all — what a learner owed for
    sport was whatever was typed into the copied billing screen.
    """
    membership = sport_service.join_team(learner=tapiwa, team=u16_boys)
    assert membership.fee == Decimal("25.0000")

    u16_boys.fee = Decimal("60.00")
    u16_boys.save(update_fields=["fee"])
    membership.refresh_from_db()

    assert membership.fee == Decimal("25.0000"), "the player keeps what was agreed"


def test_a_fee_can_be_agreed_per_player(tapiwa, u16_boys):
    membership = sport_service.join_team(
        learner=tapiwa, team=u16_boys, fee=Decimal("10.00")
    )
    assert membership.fee == Decimal("10.0000")


# ------------------------------------------------------------- eligibility


def test_a_girls_team_takes_girls(tapiwa, u16_girls):
    """
    ★ Legacy stored `gender varchar(200)` on both `sport` and `sport_categories`
    and compared it to nothing.
    """
    with pytest.raises(SportError) as exc:
        sport_service.join_team(learner=tapiwa, team=u16_girls)
    assert exc.value.code == "team_gender_mismatch"


def test_a_boys_team_takes_boys(rudo, u16_boys):
    with pytest.raises(SportError) as exc:
        sport_service.join_team(learner=rudo, team=u16_boys)
    assert exc.value.code == "team_gender_mismatch"


def test_a_mixed_team_takes_anyone(tapiwa, rudo, soccer, year):
    from apps.sport.models import Team

    mixed = Team.objects.create(
        sport=soccer, name="Mixed social", gender="any", academic_year=year
    )
    sport_service.join_team(learner=tapiwa, team=mixed)
    sport_service.join_team(learner=rudo, team=mixed)
    assert sport_service.squad_size(mixed) == 2


# -------------------------------------------------------------- membership


def test_a_learner_plays_one_team_per_sport(playing_tapiwa, tapiwa, first_eleven):
    """BR-SPT-002."""
    with pytest.raises(SportError) as exc:
        sport_service.join_team(learner=tapiwa, team=first_eleven)
    assert exc.value.code == "already_in_a_squad"


def test_a_learner_can_play_two_different_sports(
    playing_tapiwa, tapiwa, netball, year
):
    """One squad *per sport* — not one squad in total."""
    from apps.sport.models import Team

    boys_netball = Team.objects.create(
        sport=netball, name="Under-16 Boys", gender="boys", academic_year=year
    )
    membership = sport_service.join_team(learner=tapiwa, team=boys_netball)
    assert membership.pk is not None
    assert TeamMembership.objects.filter(learner=tapiwa).count() == 2


def test_a_squad_limit_is_enforced(tapiwa, tendai, u16_boys, db, seeded):
    """
    ★ BR-SPT-006. Legacy had no notion of a squad size at all — `student_sport`
    was two strings and a flag.
    """
    from apps.learners.models import Learner

    sport_service.join_team(learner=tapiwa, team=u16_boys)
    sport_service.join_team(learner=tendai, team=u16_boys)

    third = Learner.objects.create(
        admission_no="ADM00999", first_name="Third", last_name="Player", gender="male"
    )
    with pytest.raises(SportError) as exc:
        sport_service.join_team(learner=third, team=u16_boys)
    assert exc.value.code == "squad_full"


def test_no_limit_means_no_limit(rudo, u16_girls, db, seeded):
    from apps.learners.models import Learner

    for i in range(5):
        sport_service.join_team(
            learner=Learner.objects.create(
                admission_no=f"ADM0091{i}", first_name=f"P{i}", last_name="Test",
                gender="female",
            ),
            team=u16_girls,
        )
    assert sport_service.squad_size(u16_girls) == 5


def test_an_inactive_team_takes_nobody(tapiwa, u16_boys):
    u16_boys.is_active = False
    u16_boys.save(update_fields=["is_active"])
    with pytest.raises(SportError) as exc:
        sport_service.join_team(learner=tapiwa, team=u16_boys)
    assert exc.value.code == "team_inactive"


def test_an_inactive_sport_takes_nobody(tapiwa, u16_boys, soccer):
    soccer.is_active = False
    soccer.save(update_fields=["is_active"])
    with pytest.raises(SportError) as exc:
        sport_service.join_team(learner=tapiwa, team=u16_boys)
    assert exc.value.code == "sport_inactive"


# ------------------------------------------------------------------ leaving


def test_leaving_keeps_the_record(playing_tapiwa):
    """
    ★ BR-SPT-003. Legacy flipped `active int(11)` in place, so a learner who
    left a squad and one who had never joined looked identical.
    """
    sport_service.leave_team(
        membership=playing_tapiwa, left_on=date(2026, 6, 30), reason="Injury"
    )
    playing_tapiwa.refresh_from_db()

    assert playing_tapiwa.left_on == date(2026, 6, 30)
    assert playing_tapiwa.leave_reason == "Injury"
    assert not playing_tapiwa.is_current
    assert playing_tapiwa.joined_on == date(2026, 1, 20), "the join date is untouched"


def test_a_membership_cannot_end_twice(playing_tapiwa):
    sport_service.leave_team(membership=playing_tapiwa, left_on=date(2026, 6, 30))
    with pytest.raises(SportError) as exc:
        sport_service.leave_team(membership=playing_tapiwa)
    assert exc.value.code == "already_left"


def test_leaving_before_joining_is_refused(playing_tapiwa):
    with pytest.raises(SportError) as exc:
        sport_service.leave_team(membership=playing_tapiwa, left_on=date(2026, 1, 1))
    assert exc.value.code == "left_before_joined"


def test_leaving_frees_a_place(playing_tapiwa, tendai, u16_boys, db, seeded):
    from apps.learners.models import Learner

    sport_service.join_team(learner=tendai, team=u16_boys)
    assert sport_service.squad_size(u16_boys) == 2

    sport_service.leave_team(membership=playing_tapiwa, left_on=date(2026, 6, 30))
    assert sport_service.squad_size(u16_boys) == 1

    third = Learner.objects.create(
        admission_no="ADM00998", first_name="Third", last_name="Player", gender="male"
    )
    assert sport_service.join_team(learner=third, team=u16_boys).pk is not None


# ---------------------------------------------------------------- transfers


def test_transferring_keeps_the_old_spell(
    playing_tapiwa, tapiwa, first_eleven, u16_boys
):
    new = sport_service.transfer_team(
        learner=tapiwa, to_team=first_eleven, moved_on=date(2026, 5, 1)
    )
    playing_tapiwa.refresh_from_db()

    assert playing_tapiwa.left_on == date(2026, 5, 1)
    assert new.team_id == first_eleven.pk
    assert new.fee == Decimal("40.0000"), "the new team's fee, copied"
    assert sport_service.squad_size(u16_boys) == 0
    assert sport_service.squad_size(first_eleven) == 1


def test_a_learner_not_playing_cannot_be_transferred(tapiwa, first_eleven):
    with pytest.raises(SportError) as exc:
        sport_service.transfer_team(learner=tapiwa, to_team=first_eleven)
    assert exc.value.code == "not_in_a_squad"


def test_transferring_to_the_same_team_is_refused(playing_tapiwa, tapiwa, u16_boys):
    with pytest.raises(SportError) as exc:
        sport_service.transfer_team(learner=tapiwa, to_team=u16_boys)
    assert exc.value.code == "same_team"


# ------------------------------------------------------------- ★ charging


def test_a_team_fee_lands_on_the_fee_invoice(
    playing_tapiwa, tapiwa_invoice, term1, chart, period
):
    """
    ★ BR-SPT-005. `Teammember.php` was `Studentfee.php` copy-pasted — a second
    fee-collection implementation whose `addstudentfee()` had no permission
    check at all. There is one invoice per learner per term.
    """
    assert tapiwa_invoice.total == Decimal("350.0000")

    charge = sport_service.charge_term(membership=playing_tapiwa, term=term1)
    tapiwa_invoice.refresh_from_db()

    assert charge.amount == Decimal("25.0000")
    assert tapiwa_invoice.total == Decimal("375.0000"), "one invoice, one balance"
    assert charge.invoice_line.invoice_id == tapiwa_invoice.pk


def test_the_team_fee_posts_to_other_income(
    playing_tapiwa, tapiwa_invoice, term1, chart, period, posting_on
):
    from apps.finance.services import ledger_service

    tuition_before = ledger_service.account_balance(chart["4000"])["balance"]
    sport_service.charge_term(membership=playing_tapiwa, term=term1)

    assert ledger_service.account_balance(chart["4200"])["balance"] == Decimal(
        "25.0000"
    )
    assert (
        ledger_service.account_balance(chart["4000"])["balance"] == tuition_before
    ), "the team fee did not land in tuition income"


def test_a_player_is_charged_once_per_term(
    playing_tapiwa, tapiwa_invoice, term1, chart, period
):
    sport_service.charge_term(membership=playing_tapiwa, term=term1)
    with pytest.raises(SportError) as exc:
        sport_service.charge_term(membership=playing_tapiwa, term=term1)
    assert exc.value.code == "already_charged"


def test_charging_without_an_invoice_is_refused(playing_tapiwa, term1, chart, period):
    """Raising fees is Billing's job. Sport adds a line to an invoice that exists."""
    with pytest.raises(SportError) as exc:
        sport_service.charge_term(membership=playing_tapiwa, term=term1)
    assert exc.value.code == "no_invoice"


def test_a_free_team_is_not_charged(tapiwa, soccer, year, term1, db, seeded):
    from apps.sport.models import Team

    free = Team.objects.create(
        sport=soccer, name="Social kickabout", gender="any", academic_year=year
    )
    membership = sport_service.join_team(learner=tapiwa, team=free)
    with pytest.raises(SportError) as exc:
        sport_service.charge_term(membership=membership, term=term1)
    assert exc.value.code == "fee_not_positive"


def test_charging_a_team_reports_what_it_skipped(
    playing_tapiwa, tapiwa_invoice, tendai, u16_boys, term1, chart, period
):
    sport_service.join_team(learner=tendai, team=u16_boys)

    result = sport_service.charge_team(team=u16_boys, term=term1)
    assert result["charged"] == 1
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["code"] == "no_invoice"
    assert result["skipped"][0]["learner"] == "Tendai Zulu"


def test_uncharged_players(
    playing_tapiwa, tapiwa_invoice, tendai, u16_boys, term1, chart, period
):
    sport_service.join_team(learner=tendai, team=u16_boys)

    assert sport_service.uncharged_players(term=term1)["total_uncharged"] == 2

    sport_service.charge_term(membership=playing_tapiwa, term=term1)
    after = sport_service.uncharged_players(term=term1)
    assert after["total_uncharged"] == 1
    assert after["rows"][0]["name"] == "Tendai Zulu"


# ------------------------------------------------------------------ reports


def test_the_team_sheet(playing_tapiwa, u16_boys):
    result = sport_service.team_sheet(team=u16_boys)

    assert result["total_players"] == 1
    assert result["rows"][0]["admission_no"] == "ADM00901"
    assert result["rows"][0]["position"] == "Goalkeeper"
    assert result["rows"][0]["coach"] == "Farai Moyo"
    assert result["total_fee"] == Decimal("25.0000")


def test_the_team_sheet_drops_someone_who_left(playing_tapiwa, u16_boys):
    sport_service.leave_team(membership=playing_tapiwa, left_on=date(2026, 6, 30))
    assert sport_service.team_sheet(team=u16_boys)["total_players"] == 0


def test_who_played_on_a_date(playing_tapiwa, tapiwa, u16_boys, first_eleven):
    sport_service.transfer_team(
        learner=tapiwa, to_team=first_eleven, moved_on=date(2026, 5, 1)
    )
    assert sport_service.squad_size(u16_boys, as_of=date(2026, 3, 1)) == 1
    assert sport_service.squad_size(u16_boys, as_of=date(2026, 6, 1)) == 0
    assert sport_service.squad_size(first_eleven, as_of=date(2026, 6, 1)) == 1


def test_the_team_summary_flags_a_full_squad(
    playing_tapiwa, tendai, u16_boys, u16_girls
):
    sport_service.join_team(learner=tendai, team=u16_boys)

    result = sport_service.team_summary()
    row = next(r for r in result["rows"] if r["name"] == "Under-16 Boys")

    assert row["players"] == 2
    assert row["max_players"] == 2
    assert row["is_full"] is True
    assert row["fee_total"] == Decimal("50.0000")


def test_a_learner_keeps_a_playing_history(playing_tapiwa, tapiwa, first_eleven):
    """
    ★ Impossible in legacy: `student_sport` had no team, no dates and no
    history — only `active int(11)`, flipped in place.
    """
    sport_service.transfer_team(
        learner=tapiwa, to_team=first_eleven, moved_on=date(2026, 5, 1)
    )
    result = sport_service.learner_history(learner=tapiwa)

    assert len(result["rows"]) == 2
    assert result["rows"][0]["team"] == "Under-16 Boys"
    assert result["rows"][0]["left_on"] == date(2026, 5, 1)
    assert result["rows"][0]["is_current"] is False
    assert result["rows"][1]["team"] == "First XI"
    assert result["rows"][1]["is_current"] is True


def test_the_history_shows_which_terms_were_charged(
    playing_tapiwa, tapiwa, tapiwa_invoice, term1, chart, period
):
    sport_service.charge_term(membership=playing_tapiwa, term=term1)
    result = sport_service.learner_history(learner=tapiwa)
    assert result["rows"][0]["terms_charged"] == ["Term 1"]
