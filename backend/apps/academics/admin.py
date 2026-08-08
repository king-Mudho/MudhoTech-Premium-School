from django.contrib import admin

from .models import (
    ClassLevel,
    ClassSection,
    ClassTeacher,
    Section,
    Subject,
    SubjectAllocation,
    TimetableSlot,
)


class ClassSectionInline(admin.TabularInline):
    model = ClassSection
    extra = 0


@admin.register(ClassLevel)
class ClassLevelAdmin(admin.ModelAdmin):
    list_display = ("name", "sequence", "is_active")
    list_editable = ("sequence",)
    inlines = [ClassSectionInline]


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "subject_type", "is_active")
    list_filter = ("subject_type", "is_active")
    search_fields = ("name", "code")


@admin.register(SubjectAllocation)
class SubjectAllocationAdmin(admin.ModelAdmin):
    list_display = ("academic_year", "class_section", "subject", "teacher", "is_active")
    list_filter = ("academic_year", "subject", "is_active")


@admin.register(TimetableSlot)
class TimetableSlotAdmin(admin.ModelAdmin):
    list_display = ("allocation", "day_of_week", "start_time", "end_time", "room")
    list_filter = ("day_of_week",)


admin.site.register(Section)
admin.site.register(ClassTeacher)
