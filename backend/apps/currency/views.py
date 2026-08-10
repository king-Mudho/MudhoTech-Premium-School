import csv
from collections import defaultdict

from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.currency.models import ExchangeRate
from apps.currency.serializers import (
    ConversionRequestSerializer,
    ExchangeRateSerializer,
    RateAuditSerializer,
)
from apps.currency.services import currency_service
from apps.schoolsettings.models import Currency


class ExchangeRateViewSet(viewsets.ModelViewSet):
    """
    Daily rates — append-only.

    `update`, `partial_update` and `destroy` are deliberately absent. Legacy's
    edit screen wrote over `bank_rates` in place while `bank_rates_history` sat
    empty, which destroyed the previous rate and made every past report
    irreproducible. A correction here is a new row.
    """

    queryset = ExchangeRate.objects.select_related("currency")
    serializer_class = ExchangeRateSerializer
    permission_classes = [HasModulePermission]
    permission_module = "administration.exchange_rate"
    filterset_fields = ("currency", "source")
    search_fields = ("currency__code", "note")
    ordering_fields = ("effective_from", "currency__code", "rate")
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    @extend_schema(
        parameters=[
            OpenApiParameter("on_date", str, description="Defaults to today."),
            OpenApiParameter(
                "export", str, description="Pass `csv` for a CSV download."
            ),
        ]
    )
    @action(detail=False, methods=["get"])
    def current(self, request):
        """
        The rate in force for every active currency on a given date.

        This is the endpoint every financial report should use. Legacy had no
        equivalent — it re-queried `bank_rates` inside a nested loop, once per
        payment line, with no date filter and no ORDER BY.
        """
        on_date = request.query_params.get("on_date")
        if on_date:
            from django.utils.dateparse import parse_date

            parsed = parse_date(on_date)
            if parsed is None:
                return build_error(
                    "invalid_date",
                    "on_date must be YYYY-MM-DD.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            on_date = parsed
        else:
            from django.utils import timezone

            on_date = timezone.localdate()

        try:
            base = currency_service.get_base_currency()
        except currency_service.NoBaseCurrency as exc:
            return build_error("no_base_currency", str(exc), status_code=status.HTTP_409_CONFLICT)

        rows = []
        for currency in Currency.objects.filter(is_active=True).order_by("code"):
            if currency.is_base:
                rows.append(
                    {
                        "currency": currency.code,
                        "name": currency.name,
                        "rate": "1.00000000",
                        "effective_from": None,
                        "is_base": True,
                        "missing": False,
                    }
                )
                continue
            row = (
                ExchangeRate.objects.filter(
                    currency=currency, effective_from__lte=on_date
                )
                .order_by("-effective_from")
                .first()
            )
            rows.append(
                {
                    "currency": currency.code,
                    "name": currency.name,
                    "rate": str(row.rate) if row else None,
                    "effective_from": row.effective_from if row else None,
                    "is_base": False,
                    # Surfaced rather than silently treated as zero, which is what
                    # legacy did when `$row1_rate->home_rate` came back null.
                    "missing": row is None,
                }
            )

        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"exchange-rates-{on_date}.csv",
                ["Currency", "Name", f"Units per 1 {base.code}", "Effective from"],
                [
                    [r["currency"], r["name"], r["rate"] or "", r["effective_from"] or ""]
                    for r in rows
                ],
            )

        return Response(
            stringify_decimals(
                {"base_currency": base.code, "on_date": on_date, "results": rows}
            )
        )

    @extend_schema(
        parameters=[
            OpenApiParameter("currency", str, description="Currency code, e.g. ZAR."),
            OpenApiParameter("export", str, description="Pass `csv` for a download."),
        ]
    )
    @action(detail=False, methods=["get"])
    def history(self, request):
        """
        Every rate ever recorded for a currency, newest first.

        Legacy shipped a `bank_rates_history` table that no code ever wrote to,
        so this history did not exist.
        """
        code = (request.query_params.get("currency") or "").strip().upper()
        qs = ExchangeRate.objects.select_related("currency").order_by(
            "currency__code", "-effective_from"
        )
        if code:
            qs = qs.filter(currency__code=code)

        rows = [
            {
                "currency": r.currency.code,
                "rate": str(r.rate),
                "effective_from": r.effective_from,
                "source": r.source,
                "note": r.note,
                "recorded_at": r.created_at,
            }
            for r in qs
        ]

        if request.query_params.get("export") == "csv":
            return _csv_response(
                "exchange-rate-history.csv",
                ["Currency", "Rate", "Effective from", "Source", "Note", "Recorded at"],
                [
                    [
                        r["currency"],
                        r["rate"],
                        r["effective_from"],
                        r["source"],
                        r["note"],
                        r["recorded_at"].isoformat(),
                    ]
                    for r in rows
                ],
            )

        return Response(stringify_decimals({"results": rows}))


class ConvertView(APIView):
    """
    Convert an amount between two currencies at a given date's rate.

    A preview endpoint for the UI — the authoritative conversion happens inside
    the service when a payment is recorded, and is pinned onto the payment row.
    """

    permission_classes = [HasModulePermission]
    permission_module = "administration.currency"
    permission_action_map = {"post": "view"}

    @extend_schema(request=ConversionRequestSerializer, responses=None)
    def post(self, request):
        serializer = ConversionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from django.utils import timezone

        on_date = data.get("on_date") or timezone.localdate()
        try:
            result = currency_service.convert(
                data["amount"], data["from_currency"], data["to_currency"], on_date
            )
        except currency_service.NoRateAvailable as exc:
            return build_error("no_exchange_rate", str(exc), status_code=status.HTTP_409_CONFLICT)
        except currency_service.NoBaseCurrency as exc:
            return build_error("no_base_currency", str(exc), status_code=status.HTTP_409_CONFLICT)

        return Response(
            stringify_decimals(
                {
                    "amount": data["amount"],
                    "from_currency": data["from_currency"].code,
                    "to_currency": data["to_currency"].code,
                    "on_date": on_date,
                    "converted": result,
                }
            )
        )


class RateIntegrityReportView(APIView):
    """
    Data-quality report over the rate table.

    Added because legacy data migration is in scope (OQ-4) and legacy rates are
    `varchar(50)` free text. It flags what an importer could not have caught:
    active currencies with no rate at all, and suspiciously long gaps between
    rates — both of which cause silently wrong conversions rather than errors.
    """

    permission_classes = [HasModulePermission]
    permission_module = "administration.exchange_rate"
    permission_action_map = {"get": "view"}

    MAX_GAP_DAYS = 90

    @extend_schema(
        parameters=[
            OpenApiParameter("export", str, description="Pass `csv` for a download.")
        ],
        responses=RateAuditSerializer(many=True),
    )
    def get(self, request):
        from django.utils import timezone

        today = timezone.localdate()
        findings = []

        by_currency = defaultdict(list)
        for rate in ExchangeRate.objects.select_related("currency").order_by(
            "currency__code", "effective_from"
        ):
            by_currency[rate.currency].append(rate)

        for currency in Currency.objects.filter(is_active=True).order_by("code"):
            if currency.is_base:
                continue
            rates = by_currency.get(currency, [])
            if not rates:
                findings.append(
                    {
                        "currency": currency.code,
                        "effective_from": None,
                        "rate": None,
                        "issue": "no_rate",
                        "detail": (
                            "Active currency with no exchange rate. Any amount in "
                            "it cannot be converted and will be rejected."
                        ),
                    }
                )
                continue

            previous = None
            for rate in rates:
                if previous is not None:
                    gap = (rate.effective_from - previous.effective_from).days
                    if gap > self.MAX_GAP_DAYS:
                        findings.append(
                            {
                                "currency": currency.code,
                                "effective_from": rate.effective_from,
                                "rate": str(rate.rate),
                                "issue": "stale_gap",
                                "detail": (
                                    f"{gap} days with no rate change, from "
                                    f"{previous.effective_from}. Transactions in "
                                    "that window all used the older rate."
                                ),
                            }
                        )
                previous = rate

            stale_days = (today - rates[-1].effective_from).days
            if stale_days > self.MAX_GAP_DAYS:
                findings.append(
                    {
                        "currency": currency.code,
                        "effective_from": rates[-1].effective_from,
                        "rate": str(rates[-1].rate),
                        "issue": "stale_current",
                        "detail": (
                            f"The current rate is {stale_days} days old. Today's "
                            "conversions are using it."
                        ),
                    }
                )

        if request.query_params.get("export") == "csv":
            return _csv_response(
                "rate-integrity.csv",
                ["Currency", "Effective from", "Rate", "Issue", "Detail"],
                [
                    [
                        f["currency"],
                        f["effective_from"] or "",
                        f["rate"] or "",
                        f["issue"],
                        f["detail"],
                    ]
                    for f in findings
                ],
            )

        return Response(
            stringify_decimals({"generated_on": today, "results": findings})
        )


def _csv_response(filename, header, rows):
    """
    Shared CSV writer.

    Note `?export=csv`, not `?format=csv` — DRF reserves `format` for content
    negotiation and returns 404 for an unknown value.
    """
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response
