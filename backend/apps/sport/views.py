import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.sport.models import Sport, Team, TeamMembership
from apps.sport.serializers import (
    ChargeSportTermSerializer,
    ChargeTeamSerializer,
    JoinTeamSerializer,
    LeaveTeamSerializer,
    SportChargeSerializer,
    SportHistoryRowSerializer,
    SportSerializer,
    TeamMembershipSerializer,
    TeamSerializer,
    TeamSheetRowSerializer,
    TeamSummaryRowSerializer,
    TransferTeamSerializer,
    UnchargedPlayerRowSerializer,
)
from apps.sport.services import sport_service
from apps.sport.services.sport_service import SportError


def _error(exc: SportError):
    return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)


def _date_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, build_error(
            "invalid_date",
            f"{name} must be YYYY-MM-DD.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def _lookup(model, pk, label):
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise SportError("not_found", f"That {label} does not exist.")
    return obj


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class SportViewSet(AuditedViewSet):
    """
    ★ Behind `sport.sport` — a code MKS defined and never checked.
    """

    queryset = Sport.objects.all()
    serializer_class = SportSerializer
    permission_module = "sport.sport"
    search_fields = ("code", "name")
    filterset_fields = ("is_active",)
    ordering_fields = ("code", "name")

    def destroy(self, request, *args, **kwargs):
        """A sport with teams is deactivated, never deleted."""
        sport = self.get_object()
        if sport.teams.exists():
            return build_error(
                "sport_has_teams",
                f"{sport.name} has teams and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class TeamViewSet(AuditedViewSet):
    queryset = Team.objects.select_related("sport", "coach", "academic_year")
    serializer_class = TeamSerializer
    permission_module = "sport.team"
    search_fields = ("name", "sport__name", "age_group", "venue")
    filterset_fields = ("sport", "gender", "academic_year", "is_active")
    ordering_fields = ("name", "fee")

    def destroy(self, request, *args, **kwargs):
        team = self.get_object()
        if team.memberships.exists():
            return build_error(
                "team_has_players",
                f"{team.label} has playing history and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class TeamMembershipViewSet(viewsets.ModelViewSet):
    """
    Who plays for which squad.

    ★ MKS's `student_sport` held `sportcode varchar(100)`,
    `student_id varchar(100)` and `active int(11)` — two strings and a flag, with
    no team, no dates and no history.
    """

    queryset = TeamMembership.objects.select_related(
        "learner", "team__sport"
    ).prefetch_related("charges__term")
    serializer_class = TeamMembershipSerializer
    permission_classes = [HasModulePermission]
    permission_module = "sport.membership"
    search_fields = (
        "learner__first_name", "learner__last_name", "learner__admission_no",
        "team__name", "position",
    )
    filterset_fields = ("team", "learner")
    ordering_fields = ("joined_on", "left_on", "fee")
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {
        "leave": "change",
        "transfer": "change",
        # Charging raises money onto a learner's invoice and posts to the ledger.
        "charge": "approve",
        "charge_team": "approve",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        sport = self.request.query_params.get("sport")
        if sport:
            queryset = queryset.filter(team__sport_id=sport)

        current = self.request.query_params.get("current")
        if current == "true":
            queryset = queryset.filter(left_on__isnull=True)
        elif current == "false":
            queryset = queryset.filter(left_on__isnull=False)
        return queryset

    @extend_schema(
        parameters=[
            OpenApiParameter("sport", int),
            OpenApiParameter("current", str),
        ],
        request=JoinTeamSerializer,
        responses=TeamMembershipSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = JoinTeamSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            membership = sport_service.join_team(
                learner=_lookup(Learner, data["learner"], "learner"),
                team=_lookup(Team, data["team"], "team"),
                joined_on=data.get("joined_on"),
                position=data.get("position", ""),
                fee=data.get("fee"),
                note=data.get("note", ""),
                user=request.user,
            )
        except SportError as exc:
            return _error(exc)
        return Response(
            TeamMembershipSerializer(membership).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=LeaveTeamSerializer, responses=TeamMembershipSerializer)
    @action(detail=True, methods=["post"])
    def leave(self, request, pk=None):
        """The learner leaves the squad. `joined_on` is untouched."""
        serializer = LeaveTeamSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            membership = sport_service.leave_team(
                membership=self.get_object(),
                left_on=data.get("left_on"),
                reason=data.get("reason", ""),
                user=request.user,
            )
        except SportError as exc:
            return _error(exc)
        return Response(TeamMembershipSerializer(membership).data)

    @extend_schema(request=TransferTeamSerializer, responses=TeamMembershipSerializer)
    @action(detail=False, methods=["post"])
    def transfer(self, request):
        serializer = TransferTeamSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            membership = sport_service.transfer_team(
                learner=_lookup(Learner, data["learner"], "learner"),
                to_team=_lookup(Team, data["to_team"], "team"),
                moved_on=data.get("moved_on"),
                reason=data.get("reason", ""),
                position=data.get("position", ""),
                user=request.user,
            )
        except SportError as exc:
            return _error(exc)
        return Response(
            TeamMembershipSerializer(membership).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(
        request=ChargeSportTermSerializer, responses=SportChargeSerializer
    )
    @action(detail=True, methods=["post"])
    def charge(self, request, pk=None):
        """
        ★ Raise a team fee onto the learner's fee invoice.

        `Teammember.php` was `Studentfee.php` copy-pasted — a second
        fee-collection implementation whose `addstudentfee()` had no permission
        check. There is one invoice per learner per term, and this adds a line.
        """
        serializer = ChargeSportTermSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.schoolsettings.models import AcademicTerm

        try:
            charge = sport_service.charge_term(
                membership=self.get_object(),
                term=_lookup(AcademicTerm, data["term"], "term"),
                amount=data.get("amount"),
                user=request.user,
            )
        except SportError as exc:
            return _error(exc)
        return Response(
            SportChargeSerializer(charge).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=ChargeTeamSerializer, responses=None)
    @action(detail=False, methods=["post"], url_path="charge-team")
    def charge_team(self, request):
        """Charge every current member of a squad, reporting what it skipped."""
        serializer = ChargeTeamSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.schoolsettings.models import AcademicTerm

        try:
            result = sport_service.charge_team(
                team=_lookup(Team, data["team"], "team"),
                term=_lookup(AcademicTerm, data["term"], "term"),
                user=request.user,
            )
        except SportError as exc:
            return _error(exc)
        return Response(stringify_decimals(result), status=status.HTTP_201_CREATED)


class TeamSheetView(APIView):
    """
    Who plays for which squad.

    ★ MKS's equivalent lived in `Teammember::sport_search()`, behind the Billing
    `collect_fees` code. `?mine=true` narrows it to the caller's own classes.
    """

    permission_classes = [HasModulePermission]
    permission_module = "sport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("team", int),
            OpenApiParameter("sport", int),
            OpenApiParameter("as_of", str),
            OpenApiParameter(
                "mine", bool, description="Only learners in my class-sections."
            ),
            OpenApiParameter("export", str),
        ],
        responses=TeamSheetRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        from apps.academics.services import structure_service

        class_ids = None
        if request.query_params.get("mine") == "true":
            class_ids = list(
                structure_service.own_class_sections(request.user).values_list(
                    "id", flat=True
                )
            )

        result = sport_service.team_sheet(
            team=Team.objects.filter(pk=request.query_params.get("team")).first(),
            sport=Sport.objects.filter(pk=request.query_params.get("sport")).first(),
            as_of=as_of,
            class_ids=class_ids,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "team-sheet.csv",
                ["Admission no", "Name", "Sport", "Team", "Position", "Joined",
                 "Fee", "Coach"],
                [
                    [r["admission_no"], r["name"], r["sport"], r["team"],
                     r["position"], r["joined_on"], r["fee"], r["coach"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", f"{result['total_players']} players", "", "", "", "",
                    result["total_fee"], ""]],
            )
        return Response(stringify_decimals(result))


class TeamSummaryView(APIView):
    """One line per team — squad size against its limit."""

    permission_classes = [HasModulePermission]
    permission_module = "sport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("academic_year", int),
            OpenApiParameter("as_of", str),
            OpenApiParameter("export", str),
        ],
        responses=TeamSummaryRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        from apps.schoolsettings.models import AcademicYear

        result = sport_service.team_summary(
            academic_year=AcademicYear.objects.filter(
                pk=request.query_params.get("academic_year")
            ).first(),
            as_of=as_of,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "team-summary.csv",
                ["Sport", "Team", "Age group", "For", "Coach", "Venue", "Players",
                 "Limit", "Fee", "Fee total"],
                [
                    [r["sport"], r["name"], r["age_group"], r["gender"], r["coach"],
                     r["venue"], r["players"], r["max_players"] or "", r["fee"],
                     r["fee_total"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", "", "", "", result["total_players"], "", "",
                    result["total_fee"]]],
            )
        return Response(stringify_decimals(result))


class UnchargedPlayersView(APIView):
    """
    Current squad members with no charge raised for a term.

    Legacy had no way to ask this: the sport screen and the fee screen were the
    same copied controller.
    """

    permission_classes = [HasModulePermission]
    permission_module = "sport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("term", int, required=True),
            OpenApiParameter("export", str),
        ],
        responses=UnchargedPlayerRowSerializer(many=True),
    )
    def get(self, request):
        from apps.schoolsettings.models import AcademicTerm

        term = AcademicTerm.objects.filter(
            pk=request.query_params.get("term")
        ).first()
        if term is None:
            return build_error(
                "term_required", "Pass ?term=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = sport_service.uncharged_players(term=term)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "uncharged-players.csv",
                ["Admission no", "Name", "Team", "Fee"],
                [
                    [r["admission_no"], r["name"], r["team"], r["fee"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", f"{result['total_uncharged']} players", "",
                    result["total_fee"]]],
            )
        return Response(stringify_decimals(result))


class LearnerHistoryView(APIView):
    """
    Every squad a learner has played for — impossible in legacy, which had no
    team, no dates and no history on `student_sport`.
    """

    permission_classes = [HasModulePermission]
    permission_module = "sport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("learner", int, required=True)],
        responses=SportHistoryRowSerializer(many=True),
    )
    def get(self, request):
        from apps.learners.models import Learner

        learner = Learner.objects.filter(
            pk=request.query_params.get("learner")
        ).first()
        if learner is None:
            return build_error(
                "learner_required", "Pass ?learner=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            stringify_decimals(sport_service.learner_history(learner=learner))
        )
