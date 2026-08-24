"""API tests — routes, permissions, money-as-string, exports."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.sport.services import sport_service

pytestmark = pytest.mark.django_db


# ----------------------------------------------------------------- sports


def test_list_sports(admin_client, soccer, u16_boys):
    r = admin_client.get(reverse("v1:sport:sport-list"))
    assert r.status_code == 200
    row = next(x for x in r.data["results"] if x["code"] == "SOC")
    assert row["team_count"] == 1


def test_create_a_sport(admin_client):
    r = admin_client.post(
        reverse("v1:sport:sport-list"),
        {"code": "RUG", "name": "Rugby"},
        format="json",
    )
    assert r.status_code == 201
    assert r.data["is_active"] is True, "born active, not `active int(11)`"


def test_a_sport_with_teams_cannot_be_deleted(admin_client, soccer, u16_boys):
    r = admin_client.delete(reverse("v1:sport:sport-detail", args=[soccer.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "sport_has_teams"


# ------------------------------------------------------------------ teams


def test_create_a_team(admin_client, soccer, year, coach):
    r = admin_client.post(
        reverse("v1:sport:team-list"),
        {
            "sport": soccer.pk,
            "name": "Under-14 Boys",
            "age_group": "Under 14",
            "gender": "boys",
            "coach": coach.pk,
            "academic_year": year.pk,
            "fee": "22.50",
            "max_players": 15,
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["fee"] == "22.5000", "cents survive"
    assert r.data["coach_name"] == "Farai Moyo"
    assert r.data["player_count"] == 0


def test_a_team_reports_its_squad_size(admin_client, u16_boys, playing_tapiwa):
    r = admin_client.get(reverse("v1:sport:team-detail", args=[u16_boys.pk]))
    assert r.data["player_count"] == 1
    assert isinstance(r.data["fee"], str), "API_CONVENTIONS §8"


def test_a_team_with_history_cannot_be_deleted(admin_client, u16_boys, playing_tapiwa):
    r = admin_client.delete(reverse("v1:sport:team-detail", args=[u16_boys.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "team_has_players"


def test_teams_can_be_filtered(admin_client, u16_boys, u16_girls, soccer):
    r = admin_client.get(reverse("v1:sport:team-list"), {"sport": soccer.pk})
    assert r.data["count"] == 1

    r = admin_client.get(reverse("v1:sport:team-list"), {"gender": "girls"})
    assert r.data["count"] == 1


# ------------------------------------------------------------ memberships


def test_join_a_team(admin_client, tapiwa, u16_boys):
    r = admin_client.post(
        reverse("v1:sport:membership-list"),
        {
            "learner": tapiwa.pk,
            "team": u16_boys.pk,
            "joined_on": "2026-01-20",
            "position": "Goalkeeper",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["fee"] == "25.0000", "copied from the team"
    assert r.data["is_current"] is True
    assert r.data["left_on"] is None


def test_a_gender_mismatch_is_a_conflict(admin_client, tapiwa, u16_girls):
    r = admin_client.post(
        reverse("v1:sport:membership-list"),
        {"learner": tapiwa.pk, "team": u16_girls.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "team_gender_mismatch"


def test_a_full_squad_is_a_conflict(
    admin_client, playing_tapiwa, tendai, u16_boys, db, seeded
):
    from apps.learners.models import Learner

    sport_service.join_team(learner=tendai, team=u16_boys)
    third = Learner.objects.create(
        admission_no="ADM00997", first_name="Third", last_name="Player", gender="male"
    )
    r = admin_client.post(
        reverse("v1:sport:membership-list"),
        {"learner": third.pk, "team": u16_boys.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "squad_full"


def test_leave_a_team(admin_client, playing_tapiwa):
    r = admin_client.post(
        reverse("v1:sport:membership-leave", args=[playing_tapiwa.pk]),
        {"left_on": "2026-06-30", "reason": "Injury"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["left_on"] == "2026-06-30"
    assert r.data["is_current"] is False
    assert r.data["joined_on"] == "2026-01-20", "the join date is untouched"


def test_transfer_between_teams(admin_client, playing_tapiwa, tapiwa, first_eleven):
    r = admin_client.post(
        reverse("v1:sport:membership-transfer"),
        {"learner": tapiwa.pk, "to_team": first_eleven.pk, "moved_on": "2026-05-01"},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["team_label"] == "Soccer — First XI"

    playing_tapiwa.refresh_from_db()
    assert playing_tapiwa.left_on == date(2026, 5, 1)


def test_memberships_filter_to_current(admin_client, playing_tapiwa):
    r = admin_client.get(reverse("v1:sport:membership-list"), {"current": "true"})
    assert r.data["count"] == 1

    sport_service.leave_team(membership=playing_tapiwa, left_on=date(2026, 6, 30))
    r = admin_client.get(reverse("v1:sport:membership-list"), {"current": "false"})
    assert r.data["count"] == 1


def test_a_membership_cannot_be_edited(admin_client, playing_tapiwa):
    r = admin_client.put(
        reverse("v1:sport:membership-detail", args=[playing_tapiwa.pk]),
        {"fee": "999.00"},
        format="json",
    )
    assert r.status_code == 405


# -------------------------------------------------------------- charging


def test_charge_a_term_onto_the_invoice(
    accountant_client, playing_tapiwa, tapiwa_invoice, term1, chart, period
):
    """★ The team fee lands on the learner's fee invoice, not a second ledger."""
    r = accountant_client.post(
        reverse("v1:sport:membership-charge", args=[playing_tapiwa.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["amount"] == "25.0000"
    assert r.data["invoice_number"] == tapiwa_invoice.number

    tapiwa_invoice.refresh_from_db()
    assert tapiwa_invoice.total == Decimal("375.0000")


def test_charging_twice_is_a_conflict(
    accountant_client, playing_tapiwa, tapiwa_invoice, term1, chart, period
):
    sport_service.charge_term(membership=playing_tapiwa, term=term1)
    r = accountant_client.post(
        reverse("v1:sport:membership-charge", args=[playing_tapiwa.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "already_charged"


def test_charge_a_whole_team(
    accountant_client, playing_tapiwa, tapiwa_invoice, tendai, u16_boys, term1,
    chart, period,
):
    sport_service.join_team(learner=tendai, team=u16_boys)
    r = accountant_client.post(
        reverse("v1:sport:membership-charge-team"),
        {"team": u16_boys.pk, "term": term1.pk},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["charged"] == 1
    assert len(r.data["skipped"]) == 1


# ------------------------------------------------------------------ reports


def test_the_team_sheet(admin_client, playing_tapiwa):
    r = admin_client.get(reverse("v1:sport:team-sheet"))
    assert r.status_code == 200
    assert r.data["total_players"] == 1
    assert r.data["rows"][0]["name"] == "Tapiwa Ncube"
    assert r.data["rows"][0]["coach"] == "Farai Moyo"
    assert isinstance(r.data["rows"][0]["fee"], str), "API_CONVENTIONS §8"


def test_the_team_sheet_exports(admin_client, playing_tapiwa):
    r = admin_client.get(reverse("v1:sport:team-sheet"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    body = r.content.decode()
    assert "ADM00901" in body and "TOTAL" in body


def test_the_team_summary(admin_client, playing_tapiwa, u16_boys):
    r = admin_client.get(reverse("v1:sport:summary"))
    assert r.status_code == 200
    row = next(x for x in r.data["rows"] if x["name"] == "Under-16 Boys")
    assert row["players"] == 1
    assert row["max_players"] == 2
    assert row["is_full"] is False


def test_the_summary_exports(admin_client, playing_tapiwa):
    r = admin_client.get(reverse("v1:sport:summary"), {"export": "csv"})
    assert r.status_code == 200
    assert "TOTAL" in r.content.decode()


def test_uncharged_players_needs_a_term(admin_client):
    r = admin_client.get(reverse("v1:sport:uncharged"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "term_required"


def test_uncharged_players(admin_client, playing_tapiwa, term1):
    r = admin_client.get(reverse("v1:sport:uncharged"), {"term": term1.pk})
    assert r.status_code == 200
    assert r.data["total_uncharged"] == 1
    assert r.data["total_fee"] == "25.0000"


def test_learner_history(admin_client, playing_tapiwa, tapiwa, first_eleven):
    sport_service.transfer_team(
        learner=tapiwa, to_team=first_eleven, moved_on=date(2026, 5, 1)
    )
    r = admin_client.get(reverse("v1:sport:history"), {"learner": tapiwa.pk})
    assert r.status_code == 200
    assert len(r.data["rows"]) == 2


def test_a_bad_date_is_a_400(admin_client):
    r = admin_client.get(reverse("v1:sport:team-sheet"), {"as_of": "not-a-date"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------------- permissions


def test_a_teacher_sees_the_team_sheet_for_their_own_classes(
    teacher_client, teacher_user, playing_tapiwa, tapiwa_enrolment, grade4, year
):
    """A teacher who coaches needs the sheet — narrowed, like every other roll."""
    from apps.academics.models import ClassTeacher

    r = teacher_client.get(reverse("v1:sport:team-sheet"), {"mine": "true"})
    assert r.status_code == 200, "the grant works"
    assert r.data["total_players"] == 0

    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )
    r = teacher_client.get(reverse("v1:sport:team-sheet"), {"mine": "true"})
    assert r.data["total_players"] == 1


def test_a_teacher_cannot_manage_sports_or_squads(teacher_client, soccer):
    assert teacher_client.get(reverse("v1:sport:sport-list")).status_code == 403
    assert teacher_client.get(reverse("v1:sport:team-list")).status_code == 403
    assert teacher_client.get(reverse("v1:sport:membership-list")).status_code == 403


def test_charging_needs_approve_not_merely_change(db, seeded, playing_tapiwa, term1):
    """
    Charging a team fee raises money onto a learner's invoice and posts it, so
    it is an `approve` action. view/add/change is not enough.
    """
    from rest_framework.test import APIClient

    from apps.accounts.models import PermissionModule, Role, RolePermission, User

    role = Role.objects.create(code="team-manager", name="Team Manager")
    RolePermission.objects.create(
        role=role,
        module=PermissionModule.objects.get(code="sport.membership"),
        can_view=True,
        can_add=True,
        can_change=True,
        can_approve=False,
    )
    user = User.objects.create_user(username="spt-mgr", password="x")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)

    assert client.get(reverse("v1:sport:membership-list")).status_code == 200
    r = client.post(
        reverse("v1:sport:membership-charge", args=[playing_tapiwa.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 403


def test_a_cashier_is_locked_out(cashier_client):
    """`HasModulePermission` fails closed — no sport grant, no access."""
    assert cashier_client.get(reverse("v1:sport:team-sheet")).status_code == 403
    assert cashier_client.get(reverse("v1:sport:sport-list")).status_code == 403


def test_anonymous_is_rejected():
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:sport:sport-list")).status_code in (401, 403)
    assert client.get(reverse("v1:sport:team-sheet")).status_code in (401, 403)
