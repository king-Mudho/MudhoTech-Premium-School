from django.contrib import admin

from .models import Exam, ExamPaper, ExamResult


class ExamPaperInline(admin.TabularInline):
    model = ExamPaper
    extra = 0


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ("name", "academic_year", "term", "is_published", "is_active")
    list_filter = ("academic_year", "term", "is_published")
    inlines = [ExamPaperInline]


@admin.register(ExamPaper)
class ExamPaperAdmin(admin.ModelAdmin):
    list_display = ("exam", "class_section", "subject", "full_marks", "pass_marks")
    list_filter = ("exam", "class_section", "subject")


@admin.register(ExamResult)
class ExamResultAdmin(admin.ModelAdmin):
    list_display = ("paper", "enrolment", "marks_obtained", "was_present")
    list_filter = ("was_present",)
