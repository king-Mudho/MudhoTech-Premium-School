from django.contrib import admin

from .models import Book, LibraryMember, LibrarySettings, Loan


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("accession_no", "title", "author", "total_copies", "is_active")
    list_filter = ("is_active", "subject")
    search_fields = ("accession_no", "title", "author", "isbn")


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ("book", "member", "issued_on", "due_on", "returned_on", "fine")
    list_filter = ("is_lost", "fine_waived")
    date_hierarchy = "issued_on"


admin.site.register([LibraryMember, LibrarySettings])
