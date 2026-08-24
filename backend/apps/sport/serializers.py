from rest_framework import serializers

from apps.sport.models import Sport, SportCharge, Team, TeamMembership

MONEY = {"max_digits": 18, "decimal_places": 4}


class SportSerializer(serializers.ModelSerializer):
    team_count = serializers.IntegerField(source="teams.count", read_only=True)

    class Meta:
        model = Sport
        fields = ("id", "code", "name", "description", "is_active", "team_count")


class TeamSerializer(serializers.ModelSerializer):
    sport_name = serializers.CharField(source="sport.name", read_only=True)
    coach_name = serializers.CharField(source="coach.full_name", read_only=True)
    gender_display = serializers.CharField(source="get_gender_display", read_only=True)
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )
    label = serializers.CharField(read_only=True)
    player_count = serializers.SerializerMethodField()

    class Meta:
        model = Team
        fields = (
            "id", "sport", "sport_name", "name", "age_group", "gender",
            "gender_display", "coach", "coach_name", "academic_year",
            "academic_year_name", "venue", "fee", "max_players", "description",
            "is_active", "label", "player_count",
        )

    def get_player_count(self, obj) -> int:
        """Counted from the memberships — legacy had no notion of a squad size."""
        from apps.sport.services import sport_service

        return sport_service.squad_size(obj)


class SportChargeSerializer(serializers.ModelSerializer):
    term_name = serializers.CharField(source="term.name", read_only=True)
    invoice_number = serializers.CharField(
        source="invoice_line.invoice.number", read_only=True
    )

    class Meta:
        model = SportCharge
        fields = (
            "id", "membership", "term", "term_name", "invoice_line",
            "invoice_number", "amount",
        )
        read_only_fields = fields


class TeamMembershipSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    team_label = serializers.CharField(source="team.label", read_only=True)
    sport_name = serializers.CharField(source="team.sport.name", read_only=True)
    charges = SportChargeSerializer(many=True, read_only=True)
    #: Derived from the dates — there is no flag.
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = TeamMembership
        fields = (
            "id", "learner", "learner_name", "admission_no", "team", "team_label",
            "sport_name", "fee", "position", "joined_on", "left_on",
            "leave_reason", "note", "is_current", "charges",
        )
        # The fee is copied at joining and the leave date written by leaving.
        read_only_fields = ("fee", "left_on", "leave_reason")


class JoinTeamSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    team = serializers.IntegerField()
    joined_on = serializers.DateField(required=False)
    position = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=64
    )
    #: Overrides the team's fee for this player only, if the school agreed one.
    fee = serializers.DecimalField(required=False, allow_null=True, **MONEY)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class LeaveTeamSerializer(serializers.Serializer):
    left_on = serializers.DateField(required=False)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class TransferTeamSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    to_team = serializers.IntegerField()
    moved_on = serializers.DateField(required=False)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    position = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=64
    )


class ChargeSportTermSerializer(serializers.Serializer):
    term = serializers.IntegerField()
    amount = serializers.DecimalField(required=False, allow_null=True, **MONEY)


class ChargeTeamSerializer(serializers.Serializer):
    team = serializers.IntegerField()
    term = serializers.IntegerField()


# ------------------------------------------------------- report response shapes


class TeamSheetRowSerializer(serializers.Serializer):
    membership = serializers.IntegerField()
    learner = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    sport = serializers.CharField()
    team = serializers.CharField()
    position = serializers.CharField()
    joined_on = serializers.DateField()
    fee = serializers.CharField()
    coach = serializers.CharField()


class TeamSummaryRowSerializer(serializers.Serializer):
    team = serializers.IntegerField()
    sport = serializers.CharField()
    name = serializers.CharField()
    age_group = serializers.CharField()
    gender = serializers.CharField()
    coach = serializers.CharField()
    venue = serializers.CharField()
    players = serializers.IntegerField()
    max_players = serializers.IntegerField()
    is_full = serializers.BooleanField()
    fee = serializers.CharField()
    fee_total = serializers.CharField()


class SportHistoryRowSerializer(serializers.Serializer):
    membership = serializers.IntegerField()
    sport = serializers.CharField()
    team = serializers.CharField()
    position = serializers.CharField()
    joined_on = serializers.DateField()
    left_on = serializers.DateField(allow_null=True)
    leave_reason = serializers.CharField()
    fee = serializers.CharField()
    is_current = serializers.BooleanField()
    terms_charged = serializers.ListField(child=serializers.CharField())


class UnchargedPlayerRowSerializer(serializers.Serializer):
    membership = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    team = serializers.CharField()
    fee = serializers.CharField()
