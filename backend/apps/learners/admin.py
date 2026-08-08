from django.contrib import admin

from .models import (
    Enrolment,
    Guardian,
    House,
    Learner,
    LearnerCategory,
    LearnerDocument,
    LearnerGuardian,
)


class LearnerGuardianInline(admin.TabularInline):
    model = LearnerGuardian
    extra = 0


class EnrolmentInline(admin.TabularInline):
    model = Enrolment
    extra = 0


@admin.register(Learner)
class LearnerAdmin(admin.ModelAdmin):
    list_display = ("admission_no", "first_name", "last_name", "gender", "is_active")
    list_filter = ("is_active", "gender", "category", "house")
    search_fields = ("admission_no", "first_name", "last_name")
    inlines = [LearnerGuardianInline, EnrolmentInline]


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "phone", "email", "is_active")
    search_fields = ("first_name", "last_name", "phone", "email")


@admin.register(Enrolment)
class EnrolmentAdmin(admin.ModelAdmin):
    list_display = ("learner", "academic_year", "class_section", "roll_no", "is_active")
    list_filter = ("academic_year", "class_section", "is_active")


admin.site.register(LearnerCategory)
admin.site.register(House)
admin.site.register(LearnerDocument)
