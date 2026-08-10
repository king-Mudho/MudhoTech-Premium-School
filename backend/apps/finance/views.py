import csv

from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.finance.models import (
    Account,
    AccountType,
    BankReconciliation,
    FinanceSettings,
    FiscalPeriod,
    JournalEntry,
)
from apps.finance.serializers import (
    AccountSerializer,
    AccountTypeSerializer,
    BankReconciliationSerializer,
    ClearLineSerializer,
    CreateJournalEntrySerializer,
    FinanceSettingsSerializer,
    FiscalPeriodSerializer,
    JournalEntrySerializer,
    LedgerRowSerializer,
    ReverseEntrySerializer,
    StatementLineSerializer,
    TrialBalanceRowSerializer,
    UnpostedDocumentSerializer,
)
from apps.finance.services import (
    billing_posting_service,
    ledger_service,
    posting_service,
    reconciliation_service,
)
from apps.finance.services.posting_service import FinanceError


def _finance_error(exc: FinanceError):
    """
    Map a service error onto the standard envelope.

    409 rather than 400 throughout: these are conflicts with the state of the
    books — an unbalanced entry, a closed period, an already-reversed entry —
    not malformed input.
    """
    return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)


def _date_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, build_error(
            "invalid_date",
            f"{name} must be YYYY-MM-DD.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


# ------------------------------------------------------- chart of accounts


class AccountTypeViewSet(AuditedViewSet):
    queryset = AccountType.objects.all()
    serializer_class = AccountTypeSerializer
    permission_module = "finance.account"
    search_fields = ("name",)
    filterset_fields = ("account_class", "is_active")


class AccountViewSet(AuditedViewSet):
    queryset = Account.objects.select_related("type", "parent", "currency")
    serializer_class = AccountSerializer
    permission_module = "finance.account"
    search_fields = ("code", "name")
    filterset_fields = (
        "type",
        "parent",
        "is_cash_account",
        "is_bank_account",
        "is_active",
    )
    ordering_fields = ("code", "name")

    def destroy(self, request, *args, **kwargs):
        """
        An account carrying postings is never deleted — history would go with it.

        Deactivate it instead: it stays out of pickers but keeps its ledger.
        """
        account = self.get_object()
        if account.lines.exists():
            return build_error(
                "account_has_postings",
                f"{account.code} {account.name} has ledger entries and cannot be "
                "deleted. Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str, description="Defaults to today.")],
        responses=None,
    )
    @action(detail=True, methods=["get"])
    def balance(self, request, pk=None):
        account = self.get_object()
        as_of, error = _date_param(request, "as_of")
        if error:
            return error
        result = ledger_service.account_balance(account, as_of=as_of)
        return Response(
            stringify_decimals(
                {
                    "code": account.code,
                    "name": account.name,
                    "as_of": as_of,
                    "debit": result["debit"],
                    "credit": result["credit"],
                    "balance": result["balance"],
                    "normal_balance": result["normal_balance"],
                }
            )
        )


class FiscalPeriodViewSet(AuditedViewSet):
    queryset = FiscalPeriod.objects.select_related("academic_year")
    serializer_class = FiscalPeriodSerializer
    permission_module = "finance.journal"
    search_fields = ("name",)
    filterset_fields = ("is_closed", "academic_year")
    permission_action_map = {"close": "approve", "reopen": "approve"}

    @extend_schema(request=None, responses=FiscalPeriodSerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        """Close the books. Refused while any draft entry remains in the period."""
        try:
            period = posting_service.close_period(
                period=self.get_object(), user=request.user
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(FiscalPeriodSerializer(period).data)

    @extend_schema(request=None, responses=FiscalPeriodSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        period = posting_service.reopen_period(
            period=self.get_object(), user=request.user
        )
        return Response(FiscalPeriodSerializer(period).data)


# --------------------------------------------------------------- journal


class JournalEntryViewSet(viewsets.ModelViewSet):
    """
    Journal entries. Created whole, posted, reversed — never edited.

    `update` and `partial_update` are absent by design (BR-FIN-014): a posted
    entry is a historical fact. Legacy allowed any row to be updated or deleted
    outright, so a signed-off trial balance could change with nothing recording
    that it had.
    """

    queryset = JournalEntry.objects.select_related("period", "posted_by").prefetch_related(
        "lines__account"
    )
    serializer_class = JournalEntrySerializer
    permission_classes = [HasModulePermission]
    permission_module = "finance.journal"
    search_fields = ("number", "narration", "reference")
    filterset_fields = ("status", "source", "period", "entry_date")
    ordering_fields = ("entry_date", "number")
    http_method_names = ["get", "post", "delete", "head", "options"]
    permission_action_map = {"post_entry": "change", "reverse": "approve"}

    def create(self, request, *args, **kwargs):
        serializer = CreateJournalEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            entry = posting_service.create_entry(
                entry_date=data["entry_date"],
                narration=data["narration"],
                reference=data.get("reference", ""),
                lines=data["lines"],
                post=data["post"],
                user=request.user,
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(
            JournalEntrySerializer(entry).data, status=status.HTTP_201_CREATED
        )

    def destroy(self, request, *args, **kwargs):
        """Discard a draft. Posted entries are reversed, never deleted."""
        try:
            posting_service.delete_draft(entry=self.get_object())
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=JournalEntrySerializer)
    @action(detail=True, methods=["post"], url_path="post")
    def post_entry(self, request, pk=None):
        try:
            entry = posting_service.post_entry(
                entry=self.get_object(), user=request.user
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(JournalEntrySerializer(entry).data)

    @extend_schema(request=ReverseEntrySerializer, responses=JournalEntrySerializer)
    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        serializer = ReverseEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reversal = posting_service.reverse_entry(
                entry=self.get_object(),
                on_date=serializer.validated_data.get("on_date"),
                user=request.user,
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(
            JournalEntrySerializer(reversal).data, status=status.HTTP_201_CREATED
        )


# --------------------------------------------------------------- reports


class TrialBalanceView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "finance.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str, description="Pass `csv` for a download."),
        ],
        responses=TrialBalanceRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = ledger_service.trial_balance(date_from=date_from, date_to=date_to)

        if request.query_params.get("export") == "csv":
            return _csv_response(
                "trial-balance.csv",
                ["Code", "Account", "Class", "Type", "Debit", "Credit"],
                [
                    [r["code"], r["name"], r["account_class"], r["type"], r["debit"], r["credit"]]
                    for r in result["rows"]
                ]
                + [["", "TOTAL", "", "", result["total_debit"], result["total_credit"]]],
            )
        return Response(stringify_decimals(result))


class GeneralLedgerView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "finance.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("account", int, required=True),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=LedgerRowSerializer(many=True),
    )
    def get(self, request):
        account = Account.objects.filter(
            pk=request.query_params.get("account")
        ).select_related("type").first()
        if account is None:
            return build_error(
                "account_required",
                "Pass ?account=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = ledger_service.general_ledger(
            account, date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"ledger-{account.code}.csv",
                ["Date", "Entry", "Narration", "Reference", "Debit", "Credit", "Balance"],
                [
                    [r["date"], r["entry"], r["narration"], r["reference"],
                     r["debit"], r["credit"], r["balance"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class CashBookView(APIView):
    """The ledger filtered to one cash or bank account."""

    permission_classes = [HasModulePermission]
    permission_module = "finance.cashbook"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("account", int, description="Omit for the cash position."),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=LedgerRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        account_id = request.query_params.get("account")
        if not account_id:
            # No account named: the treasury view across every cash and bank
            # account. Legacy had no such summary — `cashbook` was one flat table
            # keyed by an account *name string*.
            result = ledger_service.cash_position(as_of=date_to)
            if request.query_params.get("export") == "csv":
                return _csv_response(
                    "cash-position.csv",
                    ["Code", "Account", "Bank", "Currency", "Balance"],
                    [
                        [r["code"], r["name"], "yes" if r["is_bank_account"] else "no",
                         r["currency"] or "", r["balance"]]
                        for r in result["rows"]
                    ]
                    + [["", "TOTAL", "", "", result["total"]]],
                )
            return Response(stringify_decimals(result))

        account = Account.objects.filter(pk=account_id).select_related("type").first()
        if account is None:
            return build_error(
                "account_not_found", "No such account.", status_code=status.HTTP_404_NOT_FOUND
            )
        try:
            result = ledger_service.cash_book(
                account, date_from=date_from, date_to=date_to
            )
        except FinanceError as exc:
            return _finance_error(exc)

        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"cashbook-{account.code}.csv",
                ["Date", "Entry", "Narration", "Reference", "Debit", "Credit", "Balance"],
                [
                    [r["date"], r["entry"], r["narration"], r["reference"],
                     r["debit"], r["credit"], r["balance"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class IncomeStatementView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "finance.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
            OpenApiParameter("export", str),
        ],
        responses=StatementLineSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error
        if not date_from or not date_to:
            return build_error(
                "date_range_required",
                "An income statement covers a period — pass date_from and date_to.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = ledger_service.income_statement(date_from=date_from, date_to=date_to)
        if request.query_params.get("export") == "csv":
            rows = [["INCOME", "", "", ""]]
            rows += [[r["code"], r["name"], r["type"], r["amount"]] for r in result["income"]]
            rows += [["", "Total income", "", result["total_income"]], ["EXPENSES", "", "", ""]]
            rows += [[r["code"], r["name"], r["type"], r["amount"]] for r in result["expenses"]]
            rows += [
                ["", "Total expenses", "", result["total_expenses"]],
                ["", "SURPLUS", "", result["surplus"]],
            ]
            return _csv_response(
                "income-statement.csv", ["Code", "Account", "Type", "Amount"], rows
            )
        return Response(stringify_decimals(result))


class BalanceSheetView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "finance.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str), OpenApiParameter("export", str)],
        responses=StatementLineSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error
        result = ledger_service.balance_sheet(as_of=as_of or timezone.localdate())

        if request.query_params.get("export") == "csv":
            rows = [["ASSETS", "", "", ""]]
            rows += [[r["code"], r["name"], r["type"], r["amount"]] for r in result["assets"]]
            rows += [["", "Total assets", "", result["total_assets"]], ["LIABILITIES", "", "", ""]]
            rows += [[r["code"], r["name"], r["type"], r["amount"]] for r in result["liabilities"]]
            rows += [["EQUITY", "", "", ""]]
            rows += [[r["code"], r["name"], r["type"], r["amount"]] for r in result["equity"]]
            rows += [
                ["", "Retained surplus", "", result["retained_surplus"]],
                ["", "TOTAL LIABILITIES AND EQUITY", "", result["total_liabilities_and_equity"]],
            ]
            return _csv_response(
                "balance-sheet.csv", ["Code", "Account", "Type", "Amount"], rows
            )
        return Response(stringify_decimals(result))


class GLIntegrityView(APIView):
    """
    Billing documents with no journal entry behind them.

    The control that keeps auto-posting honest — and the thing that makes the
    difference between "posting is switched off" and legacy's silent, permanent
    disconnection between the ledger and the money actually collected.
    """

    permission_classes = [HasModulePermission]
    permission_module = "finance.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=UnpostedDocumentSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        rows = billing_posting_service.unposted_billing_documents(
            date_from=date_from, date_to=date_to
        )
        payload = {
            "auto_post_billing": billing_posting_service.auto_post_enabled(),
            "results": rows,
        }
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "unposted-billing-documents.csv",
                ["Kind", "Number", "Date", "Amount"],
                [[r["kind"], r["number"], r["date"], r["amount"]] for r in rows],
            )
        return Response(stringify_decimals(payload))


# ------------------------------------------------------ bank reconciliation


class BankReconciliationViewSet(viewsets.ModelViewSet):
    queryset = BankReconciliation.objects.select_related("account")
    serializer_class = BankReconciliationSerializer
    permission_classes = [HasModulePermission]
    permission_module = "finance.bank_reconciliation"
    filterset_fields = ("account", "status", "statement_date")
    ordering_fields = ("statement_date",)
    permission_action_map = {
        "summary": "view",
        "clear": "change",
        "unclear": "change",
        "complete": "approve",
        "reopen": "approve",
    }

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reconciliation = reconciliation_service.open_reconciliation(
                account=serializer.validated_data["account"],
                statement_date=serializer.validated_data["statement_date"],
                statement_balance=serializer.validated_data["statement_balance"],
                note=serializer.validated_data.get("note", ""),
                user=request.user,
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(
            BankReconciliationSerializer(reconciliation).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(responses=None)
    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        """Book balance, uncleared items, and the difference — all computed."""
        return Response(
            stringify_decimals(reconciliation_service.summary(self.get_object()))
        )

    @extend_schema(request=ClearLineSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def clear(self, request, pk=None):
        serializer = ClearLineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reconciliation_service.clear_line(
                reconciliation=self.get_object(),
                line_id=serializer.validated_data["line"],
                cleared_on=serializer.validated_data.get("cleared_on"),
                user=request.user,
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(
            stringify_decimals(reconciliation_service.summary(self.get_object()))
        )

    @extend_schema(request=ClearLineSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def unclear(self, request, pk=None):
        serializer = ClearLineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reconciliation_service.unclear_line(
                reconciliation=self.get_object(),
                line_id=serializer.validated_data["line"],
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(
            stringify_decimals(reconciliation_service.summary(self.get_object()))
        )

    @extend_schema(request=None, responses=BankReconciliationSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        try:
            reconciliation = reconciliation_service.complete(
                reconciliation=self.get_object(), user=request.user
            )
        except FinanceError as exc:
            return _finance_error(exc)
        return Response(BankReconciliationSerializer(reconciliation).data)

    @extend_schema(request=None, responses=BankReconciliationSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        reconciliation = reconciliation_service.reopen(
            reconciliation=self.get_object(), user=request.user
        )
        return Response(BankReconciliationSerializer(reconciliation).data)


class FinanceSettingsView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "finance.account"
    permission_action_map = {"get": "view", "patch": "change"}

    @extend_schema(responses=FinanceSettingsSerializer)
    def get(self, request):
        return Response(FinanceSettingsSerializer(FinanceSettings.load()).data)

    @extend_schema(request=FinanceSettingsSerializer, responses=FinanceSettingsSerializer)
    def patch(self, request):
        serializer = FinanceSettingsSerializer(
            FinanceSettings.load(), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
