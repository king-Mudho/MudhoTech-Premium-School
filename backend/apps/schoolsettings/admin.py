from django.contrib import admin

from .models import (
    AcademicTerm,
    AcademicYear,
    Currency,
    GradeBand,
    GradeScale,
    NumberSequence,
    School,
)


class AcademicTermInline(admin.TabularInline):
    model = AcademicTerm
    extra = 0


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_current")
    inlines = [AcademicTermInline]


class GradeBandInline(admin.TabularInline):
    model = GradeBand
    extra = 0


@admin.register(GradeScale)
class GradeScaleAdmin(admin.ModelAdmin):
    list_display = ("name", "is_default", "is_active")
    inlines = [GradeBandInline]


admin.site.register(School)
admin.site.register(Currency)
admin.site.register(NumberSequence)
