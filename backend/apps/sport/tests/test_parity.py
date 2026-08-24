"""
Functional parity — Sport.

Two defining defects: a module with no permission of its own anywhere, and a
fee-collection controller that is the billing one copy-pasted.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.urls import reverse

from apps.sport.models import Sport, SportCharge, Team, TeamMembership
from apps.sport.services import sport_service
from apps.sport.services.sport_service import SportError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------ ★ the permissions


def test_parity_sport_has_permission_codes_of_its_own(cashier_client, admin_client):
    """
    ★ **Deprecate** MKS.

    Across `Sport.php`, `Teams.php` and `Teammember.php` there are 17
    `hasPrivilege` calls, and **every one names another module's code**:

        collect_fees         9   (Billing)
        class                5   (Academics)
        fees_statement       1   (Billing)
        search_due_fees      1   (Billing)
        search_fees_payment  1   (Billing)

    The codes `sport` and `teams` are never checked, by anything.
    """
    assert cashier_client.get(reverse("v1:sport:sport-list")).status_code == 403
    assert admin_client.get(reverse("v1:sport:sport-list")).status_code == 200


def test_parity_taking_money_is_gated(db, seeded, playing_tapiwa, term1):
    """
    ★ **Deprecate** MKS.

    `Teammember::addstudentfee()` — the method that records a fee payment — has
    **no permission check at all**. Nor do `delete($id)`,
    `deleteStudentDiscount()`, `deleteTransportFee()`, `reportbyclass()`,
    `printFeesByName()`, `printFeesByGroup()`, `printFeesByGroupArray()` or
    `addfeegroup()`. That is 15 of 27 methods unguarded.

    Charging is an `approve` action here, so view/add/change is not enough.
    """
    from rest_framework.test import APIClient

    from apps.accounts.models import PermissionModule, Role, RolePermission, User

    role = Role.objects.create(code="squad-clerk", name="Squad Clerk")
    RolePermission.objects.create(
        role=role,
        module=PermissionModule.objects.get(code="sport.membership"),
        can_view=True,
        can_add=True,
        can_change=True,
        can_approve=False,
    )
    user = User.objects.create_user(username="spt-clk", password="x")
    user.roles.add(role)
    client = APIClient()
    client.force_authenticate(user=user)

    r = client.post(
        reverse("v1:sport:membership-charge", args=[playing_tapiwa.pk]),
        {"term": term1.pk},
        format="json",
    )
    assert r.status_code == 403
    assert not SportCharge.objects.exists()


def test_parity_a_teacher_cannot_manage_squads(teacher_client):
    """
    ★ **Deprecate** MKS. `Sport.php` and `Teams.php` gate on the Academics
    `class` code, so anyone who could see the class structure could manage the
    school's teams.
    """
    assert teacher_client.post(
        reverse("v1:sport:sport-list"), {}, format="json"
    ).status_code == 403
    assert teacher_client.post(
        reverse("v1:sport:team-list"), {}, format="json"
    ).status_code == 403


# ------------------------------------------------------ ★ one fee ledger


def test_parity_there_is_no_second_fee_system(
    playing_tapiwa, tapiwa_invoice, term1, chart, period
):
    """
    ★ **Deprecate** MKS.

    `Teammember.php` is `Studentfee.php` copy-pasted — 635 lines against 750,
    with **24 of its 27 method names shared**: `addstudentfee`, `deleteFee`,
    `deleteStudentDiscount`, `deleteTransportFee`, `feesearch`, `geBalanceFee`,
    `getStuFeetypeBalance`, `check_deposit`, `printFeesByGroupArray`… Only
    `sport_search()` and `search_student_sport()` are its own.

    The copy did not degrade the checks — it reproduced them faithfully, holes
    included, so fixing one controller would have left the other open.

    A team fee is a fee: it becomes a line on the invoice the learner already
    has, and there is no sport fee table.
    """
    before = tapiwa_invoice.total
    charge = sport_service.charge_term(membership=playing_tapiwa, term=term1)
    tapiwa_invoice.refresh_from_db()

    assert charge.invoice_line.invoice_id == tapiwa_invoice.pk
    assert tapiwa_invoice.total == before + Decimal("25.0000")

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_name IN ('sport_sportfee', 'sport_studentsportfee')
            """
        )
        assert cursor.fetchone()[0] == 0


def test_parity_the_fee_survives_a_repricing(playing_tapiwa, u16_boys):
    """
    ★ **Improve** MKS. Legacy had no fee on a team at all, so what a learner
    owed was whatever was typed into the copied billing screen.
    """
    u16_boys.fee = Decimal("99.99")
    u16_boys.save(update_fields=["fee"])
    playing_tapiwa.refresh_from_db()

    assert playing_tapiwa.fee == Decimal("25.0000")


def test_parity_the_fee_is_not_a_string():
    """Money is `NUMERIC(18,4)` — legacy had no money column here at all."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type, numeric_scale
            FROM information_schema.columns
            WHERE table_name LIKE 'sport_%'
            AND column_name IN ('fee', 'amount')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type, scale in rows:
        assert data_type == "numeric", f"{table}.{column} is {data_type}"
        assert scale == 4, f"{table}.{column} has scale {scale}"


# ------------------------------------------------------------------- schema


def test_parity_the_sport_is_a_key_not_a_sportcode_string(u16_boys, soccer):
    """
    ★ **Deprecate** MKS. Everything joined on `sportcode varchar(200)`:
    `teams.sportcode` and `student_sport.sportcode` both pointed at
    `sport.sportcode`, so renaming a code detached every team and every
    membership.
    """
    assert u16_boys.sport_id == soccer.pk

    soccer.code = "FOOT"
    soccer.save(update_fields=["code"])
    u16_boys.refresh_from_db()
    assert u16_boys.sport.code == "FOOT", "the team followed the sport"

    team_fields = {f.name for f in Team._meta.get_fields()}
    assert "sportcode" not in team_fields


def test_parity_the_learner_is_a_key_not_a_string(playing_tapiwa, tapiwa):
    """**Deprecate** MKS. `student_sport.student_id varchar(100)`."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT data_type FROM information_schema.columns
            WHERE table_name = 'sport_teammembership' AND column_name = 'learner_id'
            """
        )
        assert cursor.fetchone()[0] in ("integer", "bigint")


def test_parity_membership_is_dated_not_flagged(playing_tapiwa, tapiwa, first_eleven):
    """
    ★ **Deprecate** MKS. `student_sport` had `active int(11)` and no dates, so a
    learner who left a squad and one who had never joined looked identical once
    the flag was flipped.
    """
    field_names = {f.name for f in TeamMembership._meta.get_fields()}
    assert "joined_on" in field_names
    assert "left_on" in field_names
    assert "active" not in field_names
    assert "is_active" not in field_names

    sport_service.transfer_team(
        learner=tapiwa, to_team=first_eleven, moved_on=date(2026, 5, 1)
    )
    assert TeamMembership.objects.filter(learner=tapiwa).count() == 2


def test_parity_the_team_relationship_is_stated_once(u16_boys, soccer):
    """
    **Deprecate** MKS. `sport.team varchar(200)` stated the sport-to-team
    relationship a **second** time, alongside the `teams` table already keyed by
    `sportcode`.
    """
    sport_fields = {f.name for f in Sport._meta.get_fields()}
    assert "team" not in sport_fields
    assert soccer.teams.filter(pk=u16_boys.pk).exists()


def test_parity_age_group_and_gender_belong_to_the_team(u16_boys, soccer):
    """
    **Deprecate** MKS. `sport` carried `gender` and `age_group`, and
    `sport_categories` repeated both — with its `sport` column a name string.
    Football is football; the under-16 boys' side is a team.
    """
    sport_fields = {f.name for f in Sport._meta.get_fields()}
    assert "gender" not in sport_fields
    assert "age_group" not in sport_fields

    assert u16_boys.age_group == "Under 16"
    assert u16_boys.gender == "boys"


def test_parity_the_dead_columns_are_gone():
    """
    **Deprecate** MKS. `sport.across` and `sport.down`, both `varchar(200)`, are
    referenced nowhere in any controller or model.
    """
    sport_fields = {f.name for f in Sport._meta.get_fields()}
    assert "across" not in sport_fields
    assert "down" not in sport_fields


def test_parity_the_coach_is_a_person(u16_boys, coach):
    """**Deprecate** MKS. `teams.coachname varchar(200)` — a name string."""
    assert u16_boys.coach_id == coach.pk

    coach.user.last_name = "Moyo-Sibanda"
    coach.user.save(update_fields=["last_name"])
    u16_boys.refresh_from_db()
    assert u16_boys.coach.full_name == "Farai Moyo-Sibanda"


def test_parity_booleans_and_timestamps_have_real_types():
    """
    **Deprecate** MKS. `active int(11)` in all four tables, and `date_captured`
    was `varchar(50)` on `sport`, `varchar(50)` on `teams` and `varchar(100)` on
    `student_sport` — the same field, three widths.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'sport_%'
            AND column_name IN ('is_active', 'created_at', 'updated_at',
                                'joined_on', 'left_on')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        if column == "is_active":
            expected = "boolean"
        elif column in ("joined_on", "left_on"):
            expected = "date"
        else:
            expected = "timestamp with time zone"
        assert data_type == expected, f"{table}.{column} is {data_type}"


def test_parity_a_membership_is_never_hard_deleted(playing_tapiwa):
    """Playing history is a record; it is soft-deleted."""
    playing_tapiwa.delete()

    assert not TeamMembership.objects.filter(pk=playing_tapiwa.pk).exists()
    assert TeamMembership.all_objects.filter(pk=playing_tapiwa.pk).exists()
