from django.contrib import admin

from .models import Department, Designation, StaffDocument, StaffProfile


class StaffDocumentInline(admin.TabularInline):
    model = StaffDocument
    extra = 0


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ("employee_id", "full_name", "department", "designation", "is_active")
    list_filter = ("is_active", "department", "designation", "contract_type")
    search_fields = ("employee_id", "user__first_name", "user__last_name")
    inlines = [StaffDocumentInline]


admin.site.register(Department)
admin.site.register(Designation)
