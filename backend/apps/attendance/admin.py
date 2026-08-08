from django.contrib import admin

from .models import AttendanceType, LearnerAttendance, StaffAttendance


@admin.register(AttendanceType)
class AttendanceTypeAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "short_code",
        "applies_to",
        "counts_as_absence",
        "is_excluded_from_rate",
        "is_active",
    )
    list_filter = ("applies_to", "is_active")


@admin.register(LearnerAttendance)
class LearnerAttendanceAdmin(admin.ModelAdmin):
    list_display = ("enrolment", "date", "attendance_type")
    list_filter = ("date", "attendance_type")


@admin.register(StaffAttendance)
class StaffAttendanceAdmin(admin.ModelAdmin):
    list_display = ("staff", "date", "attendance_type")
    list_filter = ("date", "attendance_type")
