from django.contrib import admin

from apps.sport.models import Sport, SportCharge, Team, TeamMembership


class TeamInline(admin.TabularInline):
    model = Team
    extra = 0
    fields = ("name", "age_group", "gender", "coach", "fee", "is_active")


@admin.register(Sport)
class SportAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")
    inlines = [TeamInline]


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("sport", "name", "age_group", "gender", "coach", "fee")
    list_filter = ("sport", "gender", "academic_year", "is_active")
    search_fields = ("name", "venue")


class SportChargeInline(admin.TabularInline):
    model = SportCharge
    extra = 0
    readonly_fields = ("invoice_line", "amount")


@admin.register(TeamMembership)
class TeamMembershipAdmin(admin.ModelAdmin):
    list_display = ("learner", "team", "position", "fee", "joined_on", "left_on")
    list_filter = ("team__sport", "team")
    search_fields = ("learner__admission_no", "learner__last_name", "position")
    date_hierarchy = "joined_on"
    readonly_fields = ("fee",)
    inlines = [SportChargeInline]
