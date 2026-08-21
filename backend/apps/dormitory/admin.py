from django.contrib import admin

from apps.dormitory.models import Hostel, Room, RoomAllocation, RoomType


class RoomInline(admin.TabularInline):
    model = Room
    extra = 0
    fields = ("room_no", "room_type", "bed_count", "boarding_fee", "is_active")


@admin.register(Hostel)
class HostelAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "hostel_type", "intake", "is_active")
    list_filter = ("hostel_type", "is_active")
    search_fields = ("code", "name")
    inlines = [RoomInline]


@admin.register(RoomType)
class RoomTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    search_fields = ("name",)


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("hostel", "room_no", "room_type", "bed_count", "boarding_fee")
    list_filter = ("hostel", "room_type", "is_active")
    search_fields = ("room_no",)


@admin.register(RoomAllocation)
class RoomAllocationAdmin(admin.ModelAdmin):
    list_display = ("learner", "room", "allocated_on", "vacated_on")
    list_filter = ("room__hostel", "academic_year")
    search_fields = ("learner__admission_no", "learner__last_name", "room__room_no")
    date_hierarchy = "allocated_on"
