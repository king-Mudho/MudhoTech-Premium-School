from django.contrib import admin

from .models import Homework, HomeworkEvaluation


class HomeworkEvaluationInline(admin.TabularInline):
    model = HomeworkEvaluation
    extra = 0


@admin.register(Homework)
class HomeworkAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "class_section",
        "subject",
        "assigned_on",
        "due_on",
        "is_active",
    )
    list_filter = ("academic_year", "class_section", "subject", "is_active")
    search_fields = ("title", "description")
    inlines = [HomeworkEvaluationInline]


@admin.register(HomeworkEvaluation)
class HomeworkEvaluationAdmin(admin.ModelAdmin):
    list_display = ("homework", "enrolment", "status", "evaluated_on")
    list_filter = ("status",)
