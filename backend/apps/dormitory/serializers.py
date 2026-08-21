from rest_framework import serializers

from apps.dormitory.models import Hostel, Room, RoomAllocation, RoomType

MONEY = {"max_digits": 18, "decimal_places": 4}


class HostelSerializer(serializers.ModelSerializer):
    hostel_type_display = serializers.CharField(
        source="get_hostel_type_display", read_only=True
    )
    warden_name = serializers.CharField(source="warden.full_name", read_only=True)
    room_count = serializers.IntegerField(source="rooms.count", read_only=True)

    class Meta:
        model = Hostel
        fields = (
            "id", "code", "name", "hostel_type", "hostel_type_display", "address",
            "warden", "warden_name", "intake", "description", "is_active",
            "room_count",
        )


class RoomTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoomType
        fields = ("id", "name", "description", "is_active")


class RoomSerializer(serializers.ModelSerializer):
    hostel_name = serializers.CharField(source="hostel.name", read_only=True)
    room_type_name = serializers.CharField(source="room_type.name", read_only=True)
    label = serializers.CharField(read_only=True)
    beds_taken = serializers.SerializerMethodField()
    beds_free = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = (
            "id", "hostel", "hostel_name", "room_type", "room_type_name", "room_no",
            "bed_count", "boarding_fee", "description", "is_active", "label",
            "beds_taken", "beds_free",
        )

    def get_beds_taken(self, obj) -> int:
        from apps.dormitory.services import allocation_service

        return allocation_service.beds_taken(obj)

    def get_beds_free(self, obj) -> int:
        from apps.dormitory.services import allocation_service

        return allocation_service.beds_free(obj)


class RoomAllocationSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    hostel_name = serializers.CharField(source="room.hostel.name", read_only=True)
    room_no = serializers.CharField(source="room.room_no", read_only=True)
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )
    #: Derived from the dates — there is no flag.
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = RoomAllocation
        fields = (
            "id", "learner", "learner_name", "admission_no", "room", "hostel_name",
            "room_no", "academic_year", "academic_year_name", "allocated_on",
            "vacated_on", "vacate_reason", "note", "is_current",
        )
        # The dates are the service's business: `vacated_on` is written by
        # vacating, and `allocated_on` is never overwritten by it.
        read_only_fields = ("vacated_on", "vacate_reason")


class AllocateSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    room = serializers.IntegerField()
    academic_year = serializers.IntegerField()
    allocated_on = serializers.DateField(required=False)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class VacateSerializer(serializers.Serializer):
    vacated_on = serializers.DateField(required=False)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class TransferSerializer(serializers.Serializer):
    """Vacates the old bed and takes the new one in one transaction."""

    learner = serializers.IntegerField()
    to_room = serializers.IntegerField()
    moved_on = serializers.DateField(required=False)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


# ------------------------------------------------------- report response shapes


class OccupancyRowSerializer(serializers.Serializer):
    room = serializers.IntegerField()
    hostel = serializers.CharField()
    hostel_type = serializers.CharField()
    room_no = serializers.CharField()
    room_type = serializers.CharField()
    beds = serializers.IntegerField()
    taken = serializers.IntegerField()
    free = serializers.IntegerField()
    is_full = serializers.BooleanField()
    boarding_fee = serializers.CharField()
    expected_fees = serializers.CharField()


class BoarderRollRowSerializer(serializers.Serializer):
    allocation = serializers.IntegerField()
    learner = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    gender = serializers.CharField()
    hostel = serializers.CharField()
    room_no = serializers.CharField()
    room_type = serializers.CharField()
    allocated_on = serializers.DateField()
    boarding_fee = serializers.CharField()


class HostelSummaryRowSerializer(serializers.Serializer):
    hostel = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()
    hostel_type = serializers.CharField()
    rooms = serializers.IntegerField()
    beds = serializers.IntegerField()
    taken = serializers.IntegerField()
    free = serializers.IntegerField()
    intake = serializers.IntegerField()
    over_intake = serializers.BooleanField()


class LearnerHistoryRowSerializer(serializers.Serializer):
    allocation = serializers.IntegerField()
    hostel = serializers.CharField()
    room_no = serializers.CharField()
    academic_year = serializers.CharField()
    allocated_on = serializers.DateField()
    vacated_on = serializers.DateField(allow_null=True)
    vacate_reason = serializers.CharField()
    is_current = serializers.BooleanField()
