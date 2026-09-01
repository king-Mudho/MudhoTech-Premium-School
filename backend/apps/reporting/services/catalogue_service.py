"""
The report catalogue: every report the system offers, declared once.

★ The defect this exists to fix. Legacy's sidebar linked **seven**
`Fixedassetsreports` methods:

    admin/fixedassetsreports/book
    admin/fixedassetsreports/tax
    admin/fixedassetsreports/asset_impairments
    admin/fixedassetsreports/asset_listings
    admin/fixedassetsreports/asset_type_listing
    admin/fixedassetsreports/depreciation_method_listing
    admin/fixedassetsreports/physical_location_listing

The controller defines **four**. The last three have no method and no view, so
they are plain 404s reached from the menu. The four that exist load the **balance
sheet view, copy-pasted** — `book.php`, `tax.php`, `asset_impairments.php` and
`asset_listings.php` are `balanceshe.php` with three lines changed (a page
heading, a box title, a form action) — and the controller passes them **no data
at all** and handles no POST, so they render a balance-sheet skeleton over
undefined variables.

All seven menu entries are broken, in two different ways.

Here the catalogue is data, every entry names the route it resolves to and the
permission the API itself enforces, and a test walks the whole list and asserts
that each route exists. A menu entry cannot outlive its endpoint.

BR-RPT-003  Every catalogue entry resolves to a real endpoint.
BR-RPT-004  Every entry declares the permission its endpoint enforces, so the
            menu and the API cannot disagree.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.urls import NoReverseMatch, reverse


@dataclass(frozen=True)
class Report:
    key: str
    name: str
    description: str
    #: The `reverse()` name of the endpoint that produces it.
    route: str
    #: The permission module the endpoint enforces, and the action it needs.
    module: str
    action: str = "view"
    group: str = "financial"
    #: Query parameters the report understands, for the UI to offer.
    parameters: tuple = field(default_factory=tuple)
    #: Whether the endpoint supports `?export=csv`.
    exportable: bool = True

    @property
    def path(self):
        return reverse(self.route)


DATE_RANGE = ("date_from", "date_to")
AS_OF = ("as_of",)


CATALOGUE: tuple[Report, ...] = (
    # ------------------------------------------------------------ financial
    Report(
        key="trial_balance",
        name="Trial Balance",
        description=(
            "Every account with its debit and credit balance, and whether the "
            "two sides agree."
        ),
        route="v1:finance:trial-balance",
        module="reporting.financial",
        parameters=DATE_RANGE,
    ),
    Report(
        key="income_statement",
        name="Income Statement",
        description="Income less expenses over a period.",
        route="v1:finance:income-statement",
        module="reporting.financial",
        parameters=DATE_RANGE,
    ),
    Report(
        key="balance_sheet",
        name="Balance Sheet",
        description="Assets, liabilities and equity as at a date.",
        route="v1:finance:balance-sheet",
        module="reporting.financial",
        parameters=AS_OF,
    ),
    Report(
        key="cash_flow",
        name="Cash Flow Statement",
        description=(
            "Where the cash went, by the indirect method, reconciled to the "
            "movement on the cash and bank accounts."
        ),
        route="v1:reporting:cash-flow",
        module="reporting.financial",
        parameters=DATE_RANGE,
    ),
    Report(
        key="statement_pack",
        name="Financial Statements",
        description=(
            "All four statements for one period, with the checks that tie them "
            "to each other."
        ),
        route="v1:reporting:statements",
        module="reporting.financial",
        parameters=DATE_RANGE,
    ),
    Report(
        key="general_ledger",
        name="General Ledger",
        description="Every posted line on one account, with a running balance.",
        route="v1:finance:ledger",
        module="reporting.financial",
        parameters=("account",) + DATE_RANGE,
    ),
    Report(
        key="cash_book",
        name="Cash Book",
        description="The ledger filtered to one cash or bank account.",
        route="v1:finance:cash-book",
        module="reporting.financial",
        parameters=("account",) + DATE_RANGE,
    ),
    Report(
        key="gl_integrity",
        name="Ledger Integrity",
        description="Entries that do not balance, and periods that do not tie.",
        route="v1:finance:gl-integrity",
        module="reporting.financial",
        exportable=False,
    ),
    # -------------------------------------------------------- fixed assets
    Report(
        key="asset_register",
        name="Asset Register",
        description="Every asset with its cost, depreciation to date and book value.",
        route="v1:fixedassets:register",
        module="reporting.financial",
        group="fixed_assets",
        parameters=("category", "status", "as_of"),
    ),
    Report(
        key="depreciation_schedule",
        name="Depreciation Schedule",
        description="What each asset will be charged, period by period.",
        route="v1:fixedassets:schedule",
        module="reporting.financial",
        group="fixed_assets",
        parameters=("asset", "periods"),
    ),
    Report(
        key="asset_listings",
        name="Asset Listings",
        description=(
            "Assets grouped by category, depreciation method or location — the "
            "three listings legacy's menu linked to and never built."
        ),
        route="v1:reporting:asset-listings",
        module="reporting.financial",
        group="fixed_assets",
        parameters=("group_by", "as_of"),
    ),
    Report(
        key="asset_impairments",
        name="Asset Impairments",
        description="Assets written down below cost, and the loss recognised.",
        route="v1:reporting:asset-impairments",
        module="reporting.financial",
        group="fixed_assets",
        parameters=DATE_RANGE,
    ),
    # -------------------------------------------------------------- general
    Report(
        key="learner_statement",
        name="Learner Statement",
        description="One learner's invoices, payments and running balance.",
        route="v1:billing:statement",
        module="reporting.general",
        group="general",
        parameters=("learner",) + DATE_RANGE,
    ),
    Report(
        key="outstanding_fees",
        name="Outstanding Fees",
        description="What each learner still owes.",
        route="v1:billing:outstanding",
        module="reporting.general",
        group="general",
        parameters=("class_section", "as_of"),
    ),
    # ------------------------------------------------------------------ BI
    Report(
        key="bi_dashboard",
        name="School Dashboard",
        description=(
            "Headline numbers across enrolment, attendance, fees, results and "
            "discipline."
        ),
        route="v1:analytics:dashboard",
        module="reporting.bi",
        group="bi",
        parameters=DATE_RANGE,
        exportable=False,
    ),
    Report(
        key="bi_trends",
        name="Trends",
        description="Collections, attendance or incidents, month by month.",
        route="v1:analytics:trend",
        module="reporting.bi",
        group="bi",
        parameters=("series",) + DATE_RANGE,
    ),
    Report(
        key="attendance_vs_performance",
        name="Attendance vs Performance",
        description=(
            "Whether the learners who attend more score higher, with the sample "
            "size the claim rests on."
        ),
        route="v1:analytics:attendance-vs-performance",
        module="reporting.bi",
        group="bi",
        parameters=("class_section",) + DATE_RANGE,
    ),
)


GROUPS = {
    "financial": "Financial Reports",
    "fixed_assets": "Fixed Asset Reports",
    "general": "General Reports",
    "bi": "Dashboards & Analytics",
}


class CatalogueError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def resolve(report: Report) -> str | None:
    """The URL this report lives at, or None when the route does not exist."""
    try:
        return report.path
    except NoReverseMatch:
        return None


def broken_entries() -> list[Report]:
    """
    ★ BR-RPT-003. Catalogue entries whose route does not resolve.

    This is the check legacy's menu had no way to make — and it would have
    caught three dead links in the Fixed Assets Reports submenu alone.
    """
    return [report for report in CATALOGUE if resolve(report) is None]


def available_to(user, *, group=None) -> list[dict]:
    """
    The reports this person may actually open.

    ★ BR-RPT-004 — every entry declares the permission the endpoint enforces, so
    the menu cannot offer a report the API will refuse. Legacy's four financial
    statements had **no permission check at all**, and the checks that did exist
    in those controllers sat on `studentacademicreport()` and
    `printBalanceFeesByGroup()` — methods copy-pasted from the balance-fees
    report and gated by `balance_fees_report`.
    """
    rows = []
    for report in CATALOGUE:
        if group and report.group != group:
            continue
        path = resolve(report)
        if path is None:
            # A report whose endpoint is gone is not offered, ever.
            continue
        if not _may(user, report):
            continue
        rows.append(
            {
                "key": report.key,
                "name": report.name,
                "description": report.description,
                "group": report.group,
                "group_name": GROUPS.get(report.group, report.group),
                "path": path,
                "module": report.module,
                "action": report.action,
                "parameters": list(report.parameters),
                "exportable": report.exportable,
            }
        )
    return rows


def _may(user, report: Report) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_superuser:
        return True
    return user.has_module_action(report.module, report.action)


def grouped_for(user) -> list[dict]:
    """The catalogue as the UI wants it: groups, each with its reports."""
    rows = available_to(user)
    groups = []
    for key, name in GROUPS.items():
        reports = [row for row in rows if row["group"] == key]
        if reports:
            groups.append({"key": key, "name": name, "reports": reports})
    return groups
