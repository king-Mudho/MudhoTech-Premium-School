"""
Teams, squads and the fee for playing.

Legacy joined everything on `sportcode varchar(200)`, kept membership as two
strings and an `active int(11)`, and collected the fee through a copy of the
billing controller with the money-taking method unguarded.

BR-SPT-001  A learner plays for a team, and a team belongs to a sport.
BR-SPT-002  A learner is in a squad at most once at a time.
BR-SPT-003  Leaving records a date; it does not delete the membership.
BR-SPT-004  The fee is copied when the learner joins.
BR-SPT-005  A team fee is charged onto the learner's fee invoice, once per term.
BR-SPT-006  A squad cannot exceed its limit, when one is set.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.db.models import Q
from django.utils import timezone

from apps.core.fields import ZERO
from apps.sport.models import Sport, SportCharge, Team, TeamMembership

QUANTUM = Decimal("0.0001")

#: Where a team fee's income goes, so it is not buried in tuition.
SPORT_INCOME = "4200"
#: The fee type a sport charge is raised under, created on first use.
SPORT_FEE_TYPE = "Sport"


class SportError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _q(value) -> Decimal:
    return Decimal(str(value)).quantize(QUANTUM, rounding=ROUND_HALF_UP)


def current_members(*, team=None, learner=None, as_of=None):
    """
    Who is in a squad now — or was, on a given date.

    Derived from the dates. Legacy had `active int(11)` and no dates, so a
    learner who left and one who never joined looked identical.
    """
    queryset = TeamMembership.objects.filter(left_on__isnull=True)
    if as_of is not None:
        queryset = TeamMembership.objects.filter(joined_on__lte=as_of).filter(
            Q(left_on__isnull=True) | Q(left_on__gt=as_of)
        )
    if team is not None:
        queryset = queryset.filter(team=team)
    if learner is not None:
        queryset = queryset.filter(learner=learner)
    return queryset.select_related("learner", "team__sport")


def squad_size(team, *, as_of=None) -> int:
    """Counted, never stored."""
    return current_members(team=team, as_of=as_of).count()


def _check_eligibility(*, learner, team):
    """
    A girls' team takes girls.

    Legacy stored `gender varchar(200)` on both `sport` and `sport_categories`
    and compared it to nothing — the same shape as the hostel type in module 17.
    """
    from apps.sport.models import Gender

    if team.gender == Gender.ANY:
        return
    expected = "female" if team.gender == Gender.GIRLS else "male"
    if learner.gender != expected:
        raise SportError(
            "team_gender_mismatch",
            f"{team.label} is a {team.get_gender_display().lower()} team and "
            f"{learner.full_name} is not eligible.",
        )


@transaction.atomic
def join_team(
    *, learner, team, joined_on=None, position="", fee=None, note="", user=None
) -> TeamMembership:
    """
    Put a learner in a squad.

    ★ BR-SPT-004 — the fee is copied now. Legacy had no fee on a team at all;
    what a learner owed for sport was whatever was typed into the copied billing
    screen.
    """
    joined_on = joined_on or timezone.localdate()

    if not team.is_active:
        raise SportError("team_inactive", f"{team.label} is not running.")
    if not team.sport.is_active:
        raise SportError("sport_inactive", f"{team.sport.name} is not offered.")

    _check_eligibility(learner=learner, team=team)

    # BR-SPT-002 — one squad per sport at a time.
    existing = (
        TeamMembership.objects.filter(
            learner=learner, team__sport=team.sport, left_on__isnull=True
        )
        .select_related("team")
        .first()
    )
    if existing is not None:
        raise SportError(
            "already_in_a_squad",
            f"{learner.full_name} already plays for {existing.team.label}. "
            "Move them rather than adding a second squad.",
        )

    locked = Team.objects.select_for_update().get(pk=team.pk)
    if locked.max_players and squad_size(locked) >= locked.max_players:
        raise SportError(
            "squad_full",
            f"{locked.label} is limited to {locked.max_players} players.",
        )

    return TeamMembership.objects.create(
        learner=learner,
        team=locked,
        fee=_q(fee if fee is not None else locked.fee),
        position=position,
        joined_on=joined_on,
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def leave_team(*, membership, left_on=None, reason="", user=None) -> TeamMembership:
    """BR-SPT-003. The learner leaves the squad; the record stays."""
    if membership.left_on is not None:
        raise SportError(
            "already_left", f"That membership ended on {membership.left_on}."
        )

    left_on = left_on or timezone.localdate()
    if left_on < membership.joined_on:
        raise SportError(
            "left_before_joined",
            f"They joined on {membership.joined_on}; they cannot leave on "
            f"{left_on}.",
        )

    membership.left_on = left_on
    membership.leave_reason = reason
    membership.updated_by = user
    membership.save(
        update_fields=["left_on", "leave_reason", "updated_by", "updated_at"]
    )
    return membership


@transaction.atomic
def transfer_team(
    *, learner, to_team, moved_on=None, reason="", position="", user=None
):
    """Move a learner between squads in one transaction, keeping the old spell."""
    moved_on = moved_on or timezone.localdate()

    current = (
        TeamMembership.objects.filter(
            learner=learner, team__sport=to_team.sport, left_on__isnull=True
        )
        .select_related("team")
        .first()
    )
    if current is None:
        raise SportError(
            "not_in_a_squad",
            f"{learner.full_name} does not play {to_team.sport.name}. "
            "Add them to a team instead.",
        )
    if current.team_id == to_team.pk:
        raise SportError(
            "same_team", f"{learner.full_name} already plays for {to_team.label}."
        )

    leave_team(
        membership=current,
        left_on=moved_on,
        reason=reason or f"Moved to {to_team.label}",
        user=user,
    )
    return join_team(
        learner=learner,
        team=to_team,
        joined_on=moved_on,
        position=position,
        user=user,
    )


# ------------------------------------------------------------------ charging


def sport_fee_type():
    """The fee type a team fee is raised under, created on first use."""
    from apps.billing.models import FeeType

    fee_type, _ = FeeType.objects.get_or_create(
        name=SPORT_FEE_TYPE,
        defaults={
            "code": "SPORT",
            "description": "Team fee, raised from a squad membership.",
        },
    )
    return fee_type


@transaction.atomic
def charge_term(*, membership, term, amount=None, user=None) -> SportCharge:
    """
    ★ BR-SPT-005. Raise a team fee onto the learner's fee invoice.

    `Teammember.php` was `Studentfee.php` copy-pasted — a second fee-collection
    implementation carrying the same unguarded `addstudentfee()`. There is one
    invoice per learner per term, and this adds a line to it.
    """
    from apps.billing.models import Invoice, InvoiceStatus
    from apps.billing.services import invoicing_service
    from apps.billing.services.invoicing_service import BillingError

    amount = _q(amount if amount is not None else membership.fee)
    if amount <= ZERO:
        raise SportError(
            "fee_not_positive", f"{membership.team.label} has no fee to charge."
        )

    if SportCharge.objects.filter(membership=membership, term=term).exists():
        raise SportError(
            "already_charged",
            f"{membership.learner.full_name} has already been charged for "
            f"{term} on this team.",
        )

    invoice = (
        Invoice.objects.filter(enrolment__learner=membership.learner, term=term)
        .exclude(status=InvoiceStatus.CANCELLED)
        .order_by("-id")
        .first()
    )
    if invoice is None:
        raise SportError(
            "no_invoice",
            f"{membership.learner.full_name} has no invoice for {term}. "
            "Raise their fees first, then charge the team fee onto it.",
        )

    try:
        line = invoicing_service.add_charge(
            invoice=invoice,
            fee_type=sport_fee_type(),
            amount=amount,
            description=f"Sport — {membership.team.label}",
            income_code=SPORT_INCOME,
            user=user,
        )
    except BillingError as exc:
        raise SportError(exc.code, exc.message) from exc

    return SportCharge.objects.create(
        membership=membership,
        term=term,
        invoice_line=line,
        amount=amount,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def charge_team(*, team, term, user=None):
    """
    Charge every current member of a squad.

    Reports what it could not do rather than stopping at the first refusal — a
    learner with no invoice yet should not block the rest of the squad.
    """
    charged = []
    skipped = []
    for membership in current_members(team=team):
        try:
            charged.append(charge_term(membership=membership, term=term, user=user))
        except SportError as exc:
            skipped.append(
                {
                    "learner": membership.learner.full_name,
                    "code": exc.code,
                    "reason": exc.message,
                }
            )
    return {"charged": len(charged), "skipped": skipped}


# ------------------------------------------------------------------- reports


def team_sheet(*, team=None, sport=None, as_of=None, class_ids=None):
    """
    Who plays for which squad.

    Legacy's equivalent lived in `Teammember::sport_search()`, behind the
    Billing `collect_fees` code.
    """
    memberships = current_members(team=team, as_of=as_of).select_related(
        "team__coach", "team__sport"
    )
    if sport is not None:
        memberships = memberships.filter(team__sport=sport)
    if class_ids is not None:
        memberships = memberships.filter(
            learner__enrolments__class_section_id__in=class_ids
        ).distinct()

    rows = []
    total_fee = ZERO
    for membership in memberships.order_by(
        "team__sport__code", "team__name", "learner__last_name"
    ):
        learner = membership.learner
        rows.append(
            {
                "membership": membership.pk,
                "learner": learner.pk,
                "admission_no": learner.admission_no,
                "name": learner.full_name,
                "sport": membership.team.sport.name,
                "team": membership.team.name,
                "position": membership.position,
                "joined_on": membership.joined_on,
                "fee": membership.fee,
                "coach": (
                    membership.team.coach.full_name if membership.team.coach_id else ""
                ),
            }
        )
        total_fee += membership.fee

    return {
        "as_of": as_of,
        "rows": rows,
        "total_players": len(rows),
        "total_fee": total_fee,
    }


def team_summary(*, academic_year=None, as_of=None):
    """One line per team — squad size against its limit, and the fee income."""
    teams = Team.objects.select_related("sport", "coach").filter(is_active=True)
    if academic_year is not None:
        teams = teams.filter(academic_year=academic_year)

    rows = []
    total_players = 0
    total_fee = ZERO
    for team in teams:
        members = current_members(team=team, as_of=as_of)
        size = members.count()
        fee_total = members.aggregate(t=Sum("fee"))["t"] or ZERO
        rows.append(
            {
                "team": team.pk,
                "sport": team.sport.name,
                "name": team.name,
                "age_group": team.age_group,
                "gender": team.get_gender_display(),
                "coach": team.coach.full_name if team.coach_id else "",
                "venue": team.venue,
                "players": size,
                "max_players": team.max_players,
                "is_full": bool(team.max_players) and size >= team.max_players,
                "fee": team.fee,
                "fee_total": fee_total,
            }
        )
        total_players += size
        total_fee += fee_total

    return {
        "as_of": as_of,
        "rows": rows,
        "total_players": total_players,
        "total_fee": total_fee,
    }


def learner_history(*, learner):
    """
    Every squad a learner has played for.

    ★ Impossible in legacy: `student_sport` had no team, no dates and no
    history — only `active int(11)`, flipped in place.
    """
    memberships = (
        TeamMembership.objects.filter(learner=learner)
        .select_related("team__sport")
        .prefetch_related("charges__term")
        .order_by("joined_on", "id")
    )
    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "rows": [
            {
                "membership": membership.pk,
                "sport": membership.team.sport.name,
                "team": membership.team.name,
                "position": membership.position,
                "joined_on": membership.joined_on,
                "left_on": membership.left_on,
                "leave_reason": membership.leave_reason,
                "fee": membership.fee,
                "is_current": membership.is_current,
                "terms_charged": [
                    charge.term.name for charge in membership.charges.all()
                ],
            }
            for membership in memberships
        ],
    }


def uncharged_players(*, term):
    """
    Current squad members with no charge raised for a term.

    Legacy had no way to ask this: the sport screen and the fee screen were the
    same copied controller, and nothing reconciled a squad against what was
    billed.
    """
    charged = SportCharge.objects.filter(term=term).values_list(
        "membership_id", flat=True
    )
    memberships = (
        current_members()
        .exclude(pk__in=charged)
        .order_by("team__sport__code", "team__name", "learner__last_name")
    )
    rows = [
        {
            "membership": membership.pk,
            "admission_no": membership.learner.admission_no,
            "name": membership.learner.full_name,
            "team": membership.team.label,
            "fee": membership.fee,
        }
        for membership in memberships
        if membership.fee > ZERO
    ]
    return {
        "term": term.name,
        "rows": rows,
        "total_uncharged": len(rows),
        "total_fee": sum((row["fee"] for row in rows), ZERO),
    }
