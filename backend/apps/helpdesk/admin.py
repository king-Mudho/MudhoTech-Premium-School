from django.contrib import admin

from apps.helpdesk.models import (
    ActivityNote,
    Complaint,
    ComplaintType,
    Enquiry,
    PhoneCall,
    PostalItem,
    ReferenceSource,
    VisitPurpose,
    VisitorLog,
)

for lookup in (ReferenceSource, VisitPurpose, ComplaintType):
    admin.site.register(
        lookup,
        type(
            f"{lookup.__name__}Admin",
            (admin.ModelAdmin,),
            {"list_display": ("name", "is_active"), "search_fields": ("name",)},
        ),
    )


class NoteInline(admin.TabularInline):
    model = ActivityNote
    extra = 0
    fields = ("noted_on", "note", "noted_by")


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ("reference", "name", "status", "enquired_on", "follow_up_on")
    list_filter = ("status", "source")
    search_fields = ("reference", "name", "contact")
    date_hierarchy = "enquired_on"
    readonly_fields = ("reference",)
    inlines = [NoteInline]


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ("reference", "name", "complaint_type", "status", "due_on")
    list_filter = ("status", "complaint_type")
    search_fields = ("reference", "name", "contact")
    date_hierarchy = "received_on"
    readonly_fields = ("reference",)
    inlines = [NoteInline]


@admin.register(VisitorLog)
class VisitorLogAdmin(admin.ModelAdmin):
    list_display = ("name", "purpose", "signed_in_at", "signed_out_at")
    list_filter = ("purpose",)
    search_fields = ("name", "contact")
    date_hierarchy = "signed_in_at"


@admin.register(PhoneCall)
class PhoneCallAdmin(admin.ModelAdmin):
    list_display = ("name", "direction", "called_on", "duration_minutes")
    list_filter = ("direction",)
    search_fields = ("name", "contact")


@admin.register(PostalItem)
class PostalItemAdmin(admin.ModelAdmin):
    list_display = ("reference_no", "direction", "from_title", "to_title", "posted_on")
    list_filter = ("direction",)
    search_fields = ("reference_no", "from_title", "to_title")
