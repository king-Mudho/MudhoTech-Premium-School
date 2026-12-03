/**
 * Navigation as DATA, not markup.
 *
 * The legacy sidebar was 1,826 lines of hand-written PHP with permission
 * conditionals inline (CURRENT_UI_UX_AUDIT U7). Because the menu and the
 * endpoints checked different codes, users saw items they could never open.
 *
 * Here every item declares the module code the API itself enforces, so menu
 * visibility and access can never drift apart.
 *
 * `planned` renders an item disabled with a "soon" hint rather than 404ing, so
 * a roadmap is visible without pretending functionality exists. **Nothing is
 * marked planned any more** — every navigation item resolves to a real screen
 * over a real endpoint. The flag is kept because the next deferred screen will
 * want it, not because anything uses it today.
 */

import type { LucideIcon } from "lucide-react";

import type { PermissionAction } from "@/types/api";
import {
  Banknote,
  BedDouble,
  BookOpen,
  Bus,
  BriefcaseBusiness,
  Award,
  Calculator,
  ClipboardCheck,
  Gavel,
  FileBadge,
  GraduationCap,
  HeartPulse,
  Home,
  LifeBuoy,
  NotebookPen,
  Package,
  Settings,
  Shield,
  Shirt,
  FolderDown,
  MessagesSquare,
  FileBarChart,
  ChartLine,
  Globe,
  Trophy,
  Users,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  /** Permission module code — the same code the API enforces. */
  module?: string;
  /**
   * The action the page actually needs, when `view` is not enough.
   *
   * Most modules are staff-only, so holding `view` on them implies being able
   * to use every screen in them. The Download Center is the first that is not:
   * learners and guardians hold read-only on `downloads.content` and must not
   * be offered the screens that share files or report on who fetched what.
   */
  action?: PermissionAction;
  planned?: boolean;
}

export interface NavSection {
  label: string;
  icon: LucideIcon;
  /** Permission group used to decide whether the whole section is visible. */
  group?: string;
  items: NavItem[];
}

export const NAVIGATION: NavSection[] = [
  {
    label: "Dashboard",
    icon: Home,
    items: [{ label: "My portal", href: "/portal" }, { label: "School overview", href: "/dashboard", module: "reporting.bi" }],
  },
  {
    label: "Help Desk",
    icon: LifeBuoy,
    group: "helpdesk",
    items: [
      { label: "Front Desk", href: "/helpdesk/desk", module: "helpdesk.report" },
      { label: "Admission Enquiries", href: "/helpdesk/enquiries", module: "helpdesk.enquiry" },
      { label: "Complaints", href: "/helpdesk/complaints", module: "helpdesk.complaint" },
      { label: "Visitor Book", href: "/helpdesk/visitors", module: "helpdesk.visitor" },
      { label: "Calls & Post", href: "/helpdesk/calls", module: "helpdesk.call_log" },
    ],
  },
  {
    label: "Learners",
    icon: Users,
    group: "learners",
    items: [
      { label: "All Learners", href: "/learners", module: "learners.learner" },
      { label: "Guardians", href: "/learners/guardians", module: "learners.guardian" },
      { label: "Enrolment", href: "/learners/enrolment", module: "learners.enrolment" },
    ],
  },
  {
    label: "Academics",
    icon: GraduationCap,
    group: "academics",
    items: [
      { label: "Class Levels", href: "/academics/classes", module: "academics.class_level" },
      { label: "Subjects", href: "/academics/subjects", module: "academics.subject" },
      { label: "Allocations", href: "/academics/allocations", module: "academics.subject_allocation" },
      { label: "Timetable", href: "/academics/timetable", module: "academics.timetable" },
    ],
  },
  {
    label: "Attendance",
    icon: ClipboardCheck,
    group: "attendance",
    items: [
      { label: "Learner Attendance", href: "/attendance/learners", module: "attendance.learner" },
      { label: "Attendance Report", href: "/attendance/report", module: "attendance.report" },
      { label: "Staff Attendance", href: "/attendance/staff", module: "attendance.staff" },
    ],
  },
  {
    label: "Homework",
    icon: NotebookPen,
    group: "homework",
    items: [
      { label: "Homework", href: "/homework", module: "homework.assignment" },
    ],
  },
  {
    label: "Examinations",
    icon: FileBadge,
    group: "examinations",
    items: [
      { label: "Exams", href: "/examinations/exams", module: "examinations.exam" },
      { label: "Report Cards", href: "/examinations/report-cards", module: "examinations.report_card" },
      { label: "Publish Reports", href: "/examinations/report-cards/publish", module: "examinations.report_card" },
    ],
  },
  {
    label: "Billing",
    icon: Banknote,
    group: "billing",
    items: [
      { label: "Invoices", href: "/billing/invoices", module: "billing.invoice" },
      { label: "Receipts", href: "/billing/receipts", module: "billing.payment" },
      { label: "Online Payment Review", href: "/billing/paynow-review", module: "billing.payment" },
        { label: "Receipt Exceptions", href: "/billing/receipt-exceptions", module: "billing.report" },
        { label: "Allocation History", href: "/billing/allocation-history", module: "billing.report" },
      { label: "Outstanding Fees", href: "/billing/outstanding", module: "billing.report" },
      { label: "Fee Structure", href: "/billing/fee-structure", module: "billing.fee_structure" },
      { label: "Statements", href: "/billing/statements", module: "billing.statement" },
    ],
  },
  {
    label: "Finance",
    icon: Calculator,
    group: "finance",
    items: [
      { label: "Chart of Accounts", href: "/finance/accounts", module: "finance.account" },
      { label: "Fiscal Periods", href: "/finance/periods", module: "finance.journal" },
      { label: "Journal", href: "/finance/journal", module: "finance.journal" },
      { label: "Cash Book", href: "/finance/cash-book", module: "finance.cashbook" },
      { label: "Trial Balance", href: "/finance/trial-balance", module: "finance.statement" },
      { label: "Bank Reconciliation", href: "/finance/bank-reconciliation", module: "finance.bank_reconciliation" },
      // Points at the statement pack module 26 already built rather than a
      // second screen for the same figures. Two screens for one number is the
      // legacy failure this project keeps finding — its outstanding report
      // existed twice and the two disagreed.
      { label: "Statements", href: "/reports/statements", module: "finance.statement" },
    ],
  },
  {
    label: "Customers & Suppliers",
    icon: Users,
    group: "finance",
    items: [
      { label: "Partners", href: "/partners/list", module: "partners.customer" },
      { label: "Trade Invoices", href: "/partners/invoices", module: "partners.invoice" },
      { label: "Receipts & Payments", href: "/partners/settlements", module: "partners.settlement" },
    ],
  },
  {
    label: "Fleet",
    icon: Bus,
    group: "finance",
    items: [
      { label: "Vehicles", href: "/fleet/vehicles", module: "fleet.vehicle" },
      { label: "Vehicle Expenses", href: "/fleet/expenses", module: "fleet.expense" },
    ],
  },
  {
    label: "Fixed Assets",
    icon: Package,
    group: "finance",
    items: [
      { label: "Asset Register", href: "/fixed-assets/register", module: "fixedassets.report" },
      { label: "Depreciation", href: "/fixed-assets/depreciation", module: "fixedassets.depreciation" },
      { label: "Disposals", href: "/fixed-assets/disposals", module: "fixedassets.disposal" },
    ],
  },
  {
    label: "Staff & Payroll",
    icon: BriefcaseBusiness,
    group: "payroll",
    items: [
      { label: "Staff", href: "/staff", module: "staff.profile" },
      { label: "Payroll", href: "/payroll/runs", module: "payroll.run" },
      { label: "Leave", href: "/payroll/leave", module: "payroll.leave" },
    ],
  },
  {
    label: "Library",
    icon: BookOpen,
    group: "library",
    items: [
      { label: "Catalogue", href: "/library/catalogue", module: "library.report" },
      { label: "Loans", href: "/library/loans", module: "library.issue" },
      { label: "Members", href: "/library/members", module: "library.member" },
    ],
  },
  {
    label: "Inventory",
    icon: Package,
    group: "inventory",
    items: [
      { label: "Stock", href: "/inventory/stock", module: "inventory.report" },
      { label: "Item Issues", href: "/inventory/issues", module: "inventory.issue" },
      { label: "Items", href: "/inventory/items", module: "inventory.item" },
    ],
  },
  {
    label: "Uniforms",
    icon: Shirt,
    group: "uniforms",
    items: [
      { label: "Point of Sale", href: "/uniforms/pos", module: "uniforms.pos" },
      { label: "Accounts", href: "/uniforms/accounts", module: "uniforms.statement" },
      { label: "Stock", href: "/uniforms/stock", module: "uniforms.stock" },
      { label: "Catalogue", href: "/uniforms/catalogue", module: "uniforms.item" },
    ],
  },
  {
    label: "Dormitory",
    icon: BedDouble,
    group: "dormitory",
    items: [
      { label: "Boarder Roll", href: "/dormitory/roll", module: "dormitory.report" },
      { label: "Allocations", href: "/dormitory/allocations", module: "dormitory.allocation" },
      { label: "Hostels & Rooms", href: "/dormitory/hostels", module: "dormitory.hostel" },
    ],
  },
  {
    label: "Transport",
    icon: Bus,
    group: "transport",
    items: [
      { label: "Transport Roll", href: "/transport/roll", module: "transport.report" },
      { label: "Allocations", href: "/transport/allocations", module: "transport.allocation" },
      { label: "Routes & Buses", href: "/transport/routes", module: "transport.route" },
    ],
  },
  {
    label: "Medical",
    icon: HeartPulse,
    group: "medical",
    items: [
      // Sensitive. In MKS all six checks named the Academics `class` code.
      // `alert` and `record` are separate: a teacher is told what to do, and
      // does not get the consultation history.
      { label: "Medical Alerts", href: "/medical/alerts", module: "medical.alert" },
      { label: "Health Records", href: "/medical/records", module: "medical.record" },
      { label: "Access Log", href: "/medical/access-log", module: "medical.access_log" },
    ],
  },
  {
    label: "Sport",
    icon: Trophy,
    group: "sport",
    items: [
      { label: "Team Sheet", href: "/sport/team-sheet", module: "sport.report" },
      { label: "Teams", href: "/sport/teams", module: "sport.team" },
    ],
  },
  {
    label: "Discipline",
    icon: Gavel,
    group: "discipline",
    items: [
      { label: "Incidents", href: "/discipline/incidents", module: "discipline.incident" },
      { label: "Incident Log", href: "/discipline/log", module: "discipline.report" },
    ],
  },
  {
    label: "Certificates",
    icon: Award,
    group: "certificates",
    items: [
      { label: "Issue Documents", href: "/certificates/issue", module: "certificates.issue" },
      { label: "Issue Register", href: "/certificates/register", module: "certificates.register" },
      { label: "Designs", href: "/certificates/designs", module: "certificates.template" },
      { label: "Template Editor", href: "/certificates/layouts", module: "certificates.template" },
      { label: "Signatories", href: "/certificates/signatories", module: "certificates.signatory" },
    ],
  },
  {
    label: "Messages",
    icon: MessagesSquare,
    // Deliberately no `group`: a section with a group is hidden unless the user
    // holds something in it, and "My Messages" is ungated — everyone has an
    // inbox, whatever else they hold.
    items: [
      { label: "My Messages", href: "/messages/inbox" },
      { label: "Notice Board", href: "/messages/board", module: "messaging.announcement" },
      { label: "Email & SMS", href: "/messages/compose", module: "messaging.campaign" },
    ],
  },
  {
    label: "Download Center",
    icon: FolderDown,
    group: "downloads",
    items: [
      { label: "Files Shared With Me", href: "/downloads", module: "downloads.content" },
      { label: "Manage Downloads", href: "/downloads/manage", module: "downloads.content", action: "change" },
      { label: "Usage", href: "/downloads/usage", module: "downloads.content", action: "change" },
    ],
  },
  {
    label: "Analytics",
    icon: ChartLine,
    items: [
      { label: "School Dashboard", href: "/analytics", module: "reporting.bi" },
      { label: "Trends", href: "/analytics/trends", module: "reporting.bi" },
      {
        label: "Attendance vs Performance",
        href: "/analytics/attendance-performance",
        module: "reporting.bi",
      },
    ],
  },
  {
    label: "Reports",
    icon: FileBarChart,
    group: "reporting",
    items: [
      // Ungated: the hub returns only the reports the caller may open, so
      // it is never a door to something the API would refuse. The section
      // group already hides it from anyone holding no `reporting.*` grant.
      { label: "All Reports", href: "/reports" },
      { label: "Financial Statements", href: "/reports/statements", module: "reporting.financial" },
      { label: "Cash Flow", href: "/reports/cash-flow", module: "reporting.financial" },
      { label: "Asset Listings", href: "/reports/asset-listings", module: "reporting.financial" },
      { label: "Asset Impairments", href: "/reports/impairments", module: "reporting.financial" },
    ],
  },
  {
    label: "Website",
    icon: Globe,
    group: "website",
    items: [
      { label: "Pages", href: "/website/pages", module: "website.page" },
      { label: "Messages", href: "/website/messages", module: "website.contact" },
    ],
  },
  {
    label: "Administration",
    icon: Shield,
    group: "administration",
    items: [
      { label: "Roles & Permissions", href: "/admin/roles", module: "administration.role" },
      { label: "Users", href: "/admin/users", module: "administration.user" },
      { label: "Audit Log", href: "/admin/audit-log", module: "administration.audit_log" },
    ],
  },
  {
    label: "Settings",
    icon: Settings,
    items: [
      { label: "School Profile", href: "/settings/school", module: "administration.school" },
      { label: "Academic Years & Terms", href: "/settings/academic", module: "administration.academic_year" },
      { label: "Grading Scales", href: "/settings/grading", module: "administration.grade_scale" },
      { label: "Currencies", href: "/settings/currencies", module: "administration.currency" },
      { label: "Exchange Rates", href: "/settings/exchange-rates", module: "administration.exchange_rate" },
      { label: "Document Numbering", href: "/settings/numbering", module: "administration.numbering" },
      { label: "Channels & Notifications", href: "/settings/channels", module: "messaging.settings" },
    ],
  },
];
