from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

api_v1 = [
    path("auth/", include("apps.accounts.urls")),
    path("settings/", include("apps.schoolsettings.urls")),
    path("academics/", include("apps.academics.urls")),
    path("learners/", include("apps.learners.urls")),
    path("hr/", include("apps.staff.urls")),
    path("attendance/", include("apps.attendance.urls")),
    path("homework/", include("apps.homework.urls")),
    path("examinations/", include("apps.examinations.urls")),
    path("billing/", include("apps.billing.urls")),
    path("currency/", include("apps.currency.urls")),
    path("finance/", include("apps.finance.urls")),
    path("fixed-assets/", include("apps.fixedassets.urls")),
    path("partners/", include("apps.partners.urls")),
    path("fleet/", include("apps.fleet.urls")),
    path("payroll/", include("apps.payroll.urls")),
    path("library/", include("apps.library.urls")),
    path("inventory/", include("apps.inventory.urls")),
    path("uniforms/", include("apps.uniforms.urls")),
    path("dormitory/", include("apps.dormitory.urls")),
    path("transport/", include("apps.transport.urls")),
    path("medical/", include("apps.medical.urls")),
    path("sport/", include("apps.sport.urls")),
    path("discipline/", include("apps.discipline.urls")),
    path("certificates/", include("apps.certificates.urls")),
    path("helpdesk/", include("apps.helpdesk.urls")),
    path("downloads/", include("apps.downloads.urls")),
    path("messages/", include("apps.messaging.urls")),
    path("reports/", include("apps.reporting.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("website/", include("apps.website.urls")),
    path("", include("apps.core.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include((api_v1, "v1"), namespace="v1")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema"),
        name="redoc",
    ),
]
