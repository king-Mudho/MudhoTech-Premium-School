"""
Seed the permission catalogue, the role matrix and baseline settings.

Idempotent — safe to re-run.

The permission catalogue is derived from the module inventory in
docs/MASTER_BLUEPRINT.md §3, NOT from the legacy tables. In MKS, 47 controllers
borrowed the Academics `class` permission because they had none of their own, 7
permission codes were checked in code but absent from the database, and 22 were
defined but never checked. Every module here owns its codenames.

Role assignments implement the target matrix in Blueprint §4.5, including the
owner decision (OQ-1) that Teacher, Accountant and Librarian are real working
roles — they hold zero permissions in the legacy database.
"""

from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import (
    PermissionGroup,
    PermissionModule,
    Role,
    RolePermission,
)
from apps.schoolsettings.models import Currency, NumberSequence, School

# group code -> (name, sequence, [(module code, name, supports_approve)])
CATALOGUE = {
    "administration": ("Administration", 10, [
        ("administration.school", "School Profile", False),
        ("administration.academic_year", "Academic Years", False),
        ("administration.academic_term", "Academic Terms", False),
        ("administration.grade_scale", "Grading Scales", False),
        ("administration.currency", "Currencies", False),
        ("administration.exchange_rate", "Exchange Rates", False),
        ("administration.numbering", "Document Numbering", False),
        ("administration.role", "Roles & Permissions", False),
        # `approve` covers deactivating an account and setting somebody's
        # password — the two acts that most change who can do what.
        ("administration.user", "User Accounts", True),
        ("administration.audit_log", "Audit Log", False),
        ("administration.backup", "Backup & Restore", True),
    ]),
    "academics": ("Academics", 20, [
        ("academics.class_level", "Class Levels", False),
        ("academics.section", "Sections", False),
        ("academics.subject", "Subjects", False),
        ("academics.subject_allocation", "Subject Allocation", False),
        ("academics.class_teacher", "Class Teachers", False),
        ("academics.timetable", "Timetable", False),
        ("academics.promotion", "Learner Promotion", True),
    ]),
    "learners": ("Learner Information", 30, [
        ("learners.learner", "Learners", False),
        ("learners.guardian", "Guardians", False),
        ("learners.enrolment", "Enrolment", True),
        ("learners.document", "Learner Documents", False),
        ("learners.category", "Categories & Houses", False),
        ("learners.transfer", "Learner Transfer", True),
        ("learners.report", "Learner Reports", False),
    ]),
    "staff": ("Staff", 40, [
        ("staff.profile", "Staff Profiles", False),
        ("staff.department", "Departments", False),
        ("staff.designation", "Designations", False),
    ]),
    "attendance": ("Attendance", 50, [
        # BR-ATT-008: approve = taking any class's register (cover), not just your own.
        ("attendance.learner", "Learner Attendance", True),
        ("attendance.staff", "Staff Attendance", False),
        ("attendance.report", "Attendance Reports", False),
    ]),
    "examinations": ("Examinations", 60, [
        ("examinations.exam", "Exams", True),
        ("examinations.schedule", "Exam Schedules", False),
        ("examinations.mark", "Marks Register", False),
        ("examinations.report_card", "Report Cards", True),
    ]),
    "homework": ("Homework", 70, [
        ("homework.assignment", "Homework", False),
        # BR-HW-007/008: approve = setting, marking and reviewing any class's homework.
        ("homework.evaluation", "Homework Evaluation", True),
    ]),
    "billing": ("Billing", 80, [
        ("billing.fee_structure", "Fee Structure", False),
        ("billing.invoice", "Invoices", True),
        ("billing.payment", "Payments", False),
        ("billing.discount", "Discounts", True),
        ("billing.statement", "Statements", False),
        ("billing.report", "Billing Reports", False),
    ]),
    "finance": ("Finance", 90, [
        ("finance.account", "Chart of Accounts", False),
        ("finance.journal", "Journal Entries", True),
        ("finance.cashbook", "Cash Book", False),
        ("finance.bank_reconciliation", "Bank Reconciliation", True),
        ("finance.statement", "Financial Statements", False),
    ]),
    "fixedassets": ("Fixed Assets", 100, [
        # `approve` covers writing an asset down: an impairment recognises a
        # loss and posts to the ledger, which is not a routine edit. Added in
        # module 26 with the impairment feature.
        ("fixedassets.asset", "Assets", True),
        ("fixedassets.category", "Asset Categories", False),
        ("fixedassets.depreciation", "Depreciation", True),
        ("fixedassets.disposal", "Asset Disposals", True),
        ("fixedassets.report", "Fixed Asset Reports", False),
    ]),
    "partners": ("Customers & Suppliers", 110, [
        ("partners.customer", "Customers", False),
        ("partners.supplier", "Suppliers", False),
        ("partners.invoice", "Partner Invoices", True),
        ("partners.settlement", "Receipts & Payments", False),
        ("partners.report", "Partner Reports", False),
    ]),
    # Module 12. The Blueprint filed "MV Expenses" under Customers & Suppliers,
    # but it is spend analysis over a ledger dimension, not a partner concern —
    # so it gets its own group rather than borrowing one. Borrowing a
    # neighbouring permission is the defect this rebuild exists to remove.
    "fleet": ("Fleet", 115, [
        ("fleet.vehicle", "Vehicles", False),
        ("fleet.expense", "Vehicle Expenses", False),
    ]),
    "costing": ("Cost Centres", 116, [
        ("costing.cost_centre", "Cost Centres", False),
        ("costing.analysis", "Cost Centre Analysis", False),
    ]),
    "payroll": ("Payroll", 120, [
        ("payroll.component", "Salary Components", False),
        ("payroll.salary_structure", "Salary Structures", False),
        ("payroll.run", "Payroll Runs", True),
        ("payroll.payslip", "Payslips", True),
        ("payroll.leave", "Leave Requests", True),
        ("payroll.leave_type", "Leave Types", False),
    ]),
    "library": ("Library", 130, [
        ("library.book", "Books", False),
        # Returning a book can waive a fine, so it supports approve — legacy's
        # `bookreturn()` had no permission check at all.
        ("library.issue", "Issue & Return", True),
        ("library.member", "Members", False),
        ("library.report", "Library Reports", False),
    ]),
    "inventory": ("Inventory", 140, [
        ("inventory.item", "Items", False),
        # A stock adjustment overrides the counted figure, so it is an approve
        # action — legacy let anyone flip a `+` to a `-` with no check at all.
        ("inventory.stock", "Stock", True),
        ("inventory.store", "Stores", False),
        ("inventory.issue", "Item Issue", False),
        ("inventory.report", "Inventory Reports", False),
    ]),
    "uniforms": ("Uniforms", 150, [
        ("uniforms.item", "Uniform Items", False),
        # Voiding a completed sale puts the stock back and reverses a ledger
        # posting, so it is an approve action rather than a change — legacy let
        # the sale happen inside `index()`, gated on `can_view`.
        ("uniforms.pos", "Point of Sale", True),
        ("uniforms.receipting", "Receipting", False),
        ("uniforms.stock", "Uniform Stock", False),
        ("uniforms.statement", "Uniform Statements", False),
    ]),
    "dormitory": ("Dormitory", 160, [
        ("dormitory.hostel", "Hostels", False),
        ("dormitory.room", "Rooms", False),
        ("dormitory.allocation", "Room Allocation", False),
        # The boarder roll carries learners' and guardians' phone numbers. In
        # MKS it was one of only two methods in `admin/Hostelroom.php` with no
        # permission check at all, and the class-teacher narrowing beside it was
        # commented out. It gets its own code.
        ("dormitory.report", "Boarder Roll & Occupancy", False),
    ]),
    "transport": ("Transport", 170, [
        ("transport.route", "Routes", False),
        # Which bus serves which route. The vehicles themselves are `fleet`.
        ("transport.vehicle", "Vehicle Assignment", False),
        # Charging a term's fare raises money onto a learner's invoice, so it is
        # an approve action rather than an ordinary change.
        ("transport.allocation", "Route Allocation", True),
        # The roll carries both parents' phone numbers and the driver's contact.
        # In MKS it was one of two methods in `admin/Route.php` with no check at
        # all, copy-pasted from the hostel roll. It gets its own code.
        ("transport.report", "Transport Roll & Reports", False),
    ]),
    "medical": ("Medical", 180, [
        # Sensitive. In MKS all six checks across the three controllers named the
        # Academics `class` code, `edit()` had no check at all, and creating a
        # record happened inside a `can_view`-gated `index()`.
        #
        # `alert` and `record` are deliberately separate. A class teacher needs
        # to know a child carries an adrenaline pen; they do not need the
        # consultation history. MKS had one undifferentiated record behind one
        # borrowed permission, so the only options were everything or nothing.
        ("medical.alert", "Medical Alerts", False),
        ("medical.record", "Medical Records", False),
        ("medical.allergy", "Allergy Register", False),
        ("medical.practitioner", "Practitioners", False),
        # Who has read health data. MKS recorded nothing at all.
        ("medical.access_log", "Medical Access Log", False),
    ]),
    "sport": ("Sport", 190, [
        # In MKS not one of these codes was ever checked: all 17 checks across
        # the three controllers borrowed Billing (`collect_fees` ×9,
        # `fees_statement`, `search_due_fees`, `search_fees_payment`) or
        # Academics (`class` ×5).
        ("sport.sport", "Sports", False),
        ("sport.team", "Teams", False),
        # Charging a team fee raises money onto a learner's invoice, so it is an
        # approve action rather than an ordinary change.
        ("sport.membership", "Team Membership", True),
        ("sport.report", "Team Sheets & Reports", False),
    ]),
    "discipline": ("Discipline", 200, [
        # In MKS these codes were checked correctly and **did not exist in the
        # database**, so all 12 checks denied everyone; the module was reachable
        # only through the Super-Admin short-circuit, which compares the role's
        # *name*. Here they are seeded, so the checks mean something.
        ("discipline.incident", "Incidents", True),
        ("discipline.incident_type", "Incident Types", False),
        ("discipline.report", "Discipline Reports", False),
    ]),
    "certificates": ("Certificates", 210, [
        # In MKS, designing was gated on `design_certificate` — a code whose two
        # checks were **commented out**, so it was never created and those paths
        # ran with no gate at all. Issuing was worse: the two generate
        # controllers had one check between them across 11 methods.
        # Designs are reviewed: `approve` lets someone else approve them (BR-CRT-021).
        ("certificates.template", "Certificate Designs", True),
        ("certificates.id_card_template", "ID Card Designs", True),
        # Producing a document is its own authority, and revoking one is an
        # approve.
        ("certificates.issue", "Issue Documents", True),
        ("certificates.register", "Issue Register", False),
        # Who may sign certificates, and their signature images.
        ("certificates.signatory", "Signatories", False),
    ]),
    "helpdesk": ("Help Desk", 220, [
        ("helpdesk.enquiry", "Admission Enquiries", False),
        ("helpdesk.visitor", "Visitor Book", False),
        ("helpdesk.call_log", "Phone Call Log", False),
        ("helpdesk.postal", "Postal Dispatch & Receive", False),
        ("helpdesk.complaint", "Complaints", False),
        # MKS spells this code `setup_font_office` — "font", not "front" — and
        # spells it identically in the database, so its checks do work. A wart,
        # not a defect.
        ("helpdesk.setup", "Help Desk Setup", False),
        ("helpdesk.report", "Front Office Reports", False),
    ]),
    "downloads": ("Download Center", 230, [
        ("downloads.content", "Content", False),
    ]),
    "messaging": ("Messaging", 240, [
        ("messaging.announcement", "Notice Board", False),
        # `approve` gates *sending*, which is a separate act from composing a
        # draft: a blast to the whole school costs money and cannot be recalled.
        # Legacy gated the compose *form* and left the three send methods open.
        ("messaging.campaign", "Email & SMS", True),
        ("messaging.settings", "Channels & Notification Rules", False),
    ]),
    "reporting": ("Reports", 250, [
        ("reporting.general", "General Reports", False),
        ("reporting.financial", "Financial Reports", False),
        ("reporting.bi", "BI Dashboards", False),
    ]),
    # Module 29. `approve` gates publishing: putting something in front of the
    # public is a different act from drafting it, and MKS's public reader
    # ignored the publish flag entirely.
    "website": ("Public Website", 260, [
        ("website.page", "Pages", True),
        ("website.post", "News, Events & Gallery", True),
        ("website.menu", "Navigation", False),
        ("website.contact", "Contact Messages", True),
        ("website.settings", "Website Settings", False),
    ]),
}

FULL = ("view", "add", "change", "delete", "approve")
RW = ("view", "add", "change")
RO = ("view",)

# role code -> (name, is_system, is_superuser_role, {module or group prefix: actions})
ROLES = {
    "super_admin": ("Super Admin", True, True, {}),
    "admin": ("Admin", True, False, {
        "administration.*": RW,
        # Administering accounts is squarely the school administrator's job, so
        # they hold the `approve` that deactivation and password resets need.
        # A later entry unions with the wildcard above rather than replacing it.
        "administration.user": FULL,
        "academics.*": FULL,
        "learners.*": FULL,
        "staff.*": FULL,
        "attendance.*": FULL,
        "examinations.*": FULL,
        "homework.*": FULL,
        "billing.*": FULL,
        "finance.*": RW,
        "fixedassets.*": RW,
        "partners.*": RW,
        "payroll.*": FULL,
        "library.*": FULL,
        "inventory.*": FULL,
        "uniforms.*": FULL,
        "dormitory.*": FULL,
        "transport.*": FULL,
        # Deliberately NOT `medical.*`: an administrator manages the registers
        # and can audit who read what, but the clinical detail belongs to the
        # people who need it clinically.
        "medical.alert": FULL,
        "medical.allergy": FULL,
        "medical.practitioner": FULL,
        "medical.access_log": RO,
        "sport.*": FULL,
        "discipline.*": FULL,
        "certificates.*": FULL,
        # A registrar issues documents; designing them is an administrative act.
        "helpdesk.*": FULL,
        "downloads.*": FULL,
        "messaging.*": FULL,
        "reporting.*": RO,
        "website.*": FULL,
    }),
    # OQ-1: a real role. Zero permissions in the legacy DB.
    "teacher": ("Teacher", True, False, {
        # Teachers need to see the structure they teach within; `?mine=true`
        # narrows class-sections to their own (BR-ACAD-009).
        "academics.class_level": RO,
        "academics.section": RO,
        "academics.class_teacher": RO,
        "academics.subject_allocation": RO,
        "academics.subject": RO,
        "academics.timetable": RO,
        "learners.learner": RO,
        "attendance.learner": RW,
        "attendance.report": RO,
        "examinations.exam": RO,
        "examinations.schedule": RO,
        "examinations.mark": RW,
        "examinations.report_card": RO,
        "homework.*": RW,
        # BR-DIS-005: logs and sees incidents, narrowed to their own
        # class-sections by `?mine=true`. Resolving one is not theirs.
        "discipline.incident": ("view", "add"),
        "discipline.report": RO,
        # BR-MED-002: the alert, not the record. A teacher must know a child
        # carries an adrenaline pen; the consultation history is not theirs.
        # `?mine=true` narrows it to their own class-sections.
        "medical.alert": RO,
        # Sharing assignments and study material is the teacher's own job —
        # `assignment()` and `studymaterial()` were their screens in MKS.
        "downloads.content": RW,
        # BR-DRM-007 / BR-TRN-006: gated here and narrowed to their own
        # class-sections in the view. MKS gated both on nothing and commented
        # the narrowing out — in the transport case by copy-pasting the hostel
        # method, disabled guard included.
        "dormitory.report": RO,
        "transport.report": RO,
        # A teacher who coaches needs the team sheet, narrowed the same way.
        "sport.report": RO,
        # Posts notices to their own classes. Sending email and SMS out of the
        # school is not a teacher's call — in MKS it was nobody's call, because
        # the three send methods had no permission check at all.
        "messaging.announcement": RW,
    }),
    # OQ-1: a real role. Gets the finance access MKS accidentally denied it.
    "accountant": ("Accountant", True, False, {
        "learners.learner": RO,
        "billing.*": FULL,
        "finance.*": FULL,
        # Posting a depreciation run and approving a disposal are `approve`
        # actions, so RW would leave the accountant able to prepare a run but
        # not post it — the same shape of gap MKS had everywhere.
        "fixedassets.*": FULL,
        "partners.*": FULL,
        "fleet.*": FULL,
        "costing.*": FULL,
        "payroll.payslip": RO,
        # The other half of the separation: finance authorises and pays what HR
        # prepared. MKS had no approval step at all — a payslip existed the
        # moment the form was submitted.
        "payroll.run": FULL,
        "payroll.component": RO,
        "uniforms.statement": RO,
        "uniforms.stock": RO,
        # A fare lands on a fee invoice and in the ledger, so the accountant
        # both raises it and reports on it.
        "transport.allocation": FULL,
        "transport.report": RO,
        "sport.membership": FULL,
        "sport.report": RO,
        "reporting.financial": RO,
        "reporting.general": RO,
        "administration.numbering": RO,
        "administration.currency": RO,
        # Entering the daily rate is a finance operation, not an IT one — in MKS
        # it was gated on the Academics `section` permission, which is why an
        # accountant could not do it and a class teacher could.
        "administration.exchange_rate": FULL,
    }),
    # OQ-1: a real role.
    "librarian": ("Librarian", True, False, {
        "library.*": FULL,
        "learners.learner": RO,
        "staff.profile": RO,
    }),
    # OQ-1 shape: MKS had no role for this, which is exactly why health records
    # ended up behind the Academics `class` code. Separating `alert` from
    # `record` only means something if someone holds `record` — otherwise it is
    # the payroll gap again, where nobody could do the job.
    "school_nurse": ("School Nurse", True, False, {
        "learners.learner": RO,
        "medical.alert": FULL,
        "medical.record": FULL,
        "medical.allergy": FULL,
        "medical.practitioner": FULL,
        "medical.access_log": RO,
        "staff.profile": RO,
    }),
    # A Download Centre exists so learners and guardians can fetch things, and
    # neither had a role to hold the permission — the same shape of gap as
    # `school_nurse` in module 19. These grants are deliberately narrow: they
    # cover this module only. Whichever module builds the learner and guardian
    # portals owns the rest of what they can see.
    "learner": ("Learner", True, False, {
        "downloads.content": RO,
        # Reads the board. The inbox needs no grant — it is filtered to the
        # person asking, and your own messages are yours.
        "messaging.announcement": RO,
    }),
    "guardian": ("Guardian", True, False, {
        "downloads.content": RO,
        "messaging.announcement": RO,
    }),
    "cashier": ("Cashier", True, False, {
        "learners.learner": RO,
        "billing.invoice": RO,
        "billing.payment": ("view", "add"),
        "billing.statement": RO,
        # A cashier has to see today's rate to take a foreign-currency payment,
        # but must not be able to set it — that separation is the whole control.
        "administration.currency": RO,
        "administration.exchange_rate": RO,
        # MKS granted Cashier uniform permissions that had no effect, because the
        # controllers checked `class` instead. Here the grant actually works.
        "uniforms.item": RO,
        # RW, not view+add: filling and completing a sale are `change`
        # actions on the sale, and selling is the whole of the job. `approve`
        # is deliberately withheld — voiding reverses a ledger posting.
        "uniforms.pos": RW,
        "uniforms.receipting": RW,
        "uniforms.statement": RO,
        "uniforms.stock": RO,
        # MKS locked Cashier out of the Cash Book entirely (Blueprint §4.3).
        "finance.cashbook": RW,
        "helpdesk.*": RW,
    }),
    "hr_officer": ("HR Officer", True, False, {
        "staff.*": FULL,
        "attendance.staff": FULL,
        "attendance.report": RO,
        "payroll.component": FULL,
        "payroll.salary_structure": FULL,
        "payroll.leave_type": FULL,
        "payroll.leave": FULL,
        # HR prepares a run but does not approve it: approving posts money to
        # the ledger, and preparing and authorising pay should not be the same
        # person. RW deliberately excludes `approve`.
        "payroll.run": RW,
        "payroll.payslip": RO,
    }),
}

SEQUENCES = [
    ("admission_no", "Learner Admission Number", "ADM", 5),
    ("employee_id", "Staff Employee ID", "EMP", 4),
    ("fee_receipt", "Fee Receipt Number", "REC", 6),
    ("fee_invoice", "Fee Invoice Number", "INV", 6),
    ("payslip", "Payslip Number", "PSL", 6),
    ("journal_entry", "Journal Entry Number", "JNL", 6),
    ("asset_code", "Fixed Asset Code", "FA", 5),
    ("partner_code", "Customer / Supplier Code", "P", 5),
    ("sales_invoice", "Sales Invoice Number", "SIN", 6),
    ("purchase_invoice", "Purchase Invoice Number", "PIN", 6),
    ("partner_receipt", "Customer Receipt Number", "CRC", 6),
    ("partner_payment", "Supplier Payment Number", "SPY", 6),
    ("uniform_receipt", "Uniform Receipt Number", "UNI", 6),
    ("uniform_payment", "Uniform Payment Number", "UPY", 6),
    ("incident", "Incident Reference", "INC", 6),
    # Every issued document gets a serial, so it can be cited and verified.
    ("certificate", "Certificate Serial", "CERT", 6),
    ("id_card", "ID Card Serial", "IDC", 6),
    ("enquiry", "Admission Enquiry Reference", "ENQ", 6),
    ("complaint", "Complaint Reference", "CMP", 6),
]

# (code, name, short_code, applies_to, counts_as_absence, excluded_from_rate, seq)
# BR-ATT-001: legacy stored raw HTML in `key_value`, e.g.
# '<b class="text text-success">P</b>'. Short codes here are plain text.
ATTENDANCE_TYPES = [
    ("present", "Present", "P", "both", False, False, 10),
    ("absent", "Absent", "A", "both", True, False, 20),
    ("late", "Late", "L", "both", False, False, 30),
    ("late_excused", "Late with excuse", "E", "learner", False, False, 40),
    ("half_day", "Half day", "H", "both", False, False, 50),
    ("holiday", "Holiday", "X", "both", False, True, 60),
]

CURRENCIES = [
    ("USD", "United States Dollar", "$", 2, True),
    ("ZWG", "Zimbabwe Gold", "ZiG", 2, False),
]


class Command(BaseCommand):
    help = "Seed permission catalogue, roles, and baseline settings (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        modules_by_code = self._seed_catalogue()
        self._seed_roles(modules_by_code)
        self._seed_settings()
        self.stdout.write(self.style.SUCCESS("Foundation seed complete."))

    def _seed_catalogue(self):
        modules_by_code = {}
        for group_code, (group_name, sequence, modules) in CATALOGUE.items():
            group, _ = PermissionGroup.objects.update_or_create(
                code=group_code,
                defaults={"name": group_name, "sequence": sequence, "is_active": True},
            )
            for index, (code, name, approves) in enumerate(modules):
                module, _ = PermissionModule.objects.update_or_create(
                    code=code,
                    defaults={
                        "group": group,
                        "name": name,
                        "sequence": index * 10,
                        "supports_approve": approves,
                        "is_active": True,
                    },
                )
                modules_by_code[code] = module
        self.stdout.write(
            f"  permission catalogue: {len(CATALOGUE)} groups, "
            f"{len(modules_by_code)} modules"
        )
        return modules_by_code

    def _resolve(self, pattern, modules_by_code):
        if pattern.endswith(".*"):
            prefix = pattern[:-1]
            return [m for code, m in modules_by_code.items() if code.startswith(prefix)]
        module = modules_by_code.get(pattern)
        return [module] if module else []

    def _seed_roles(self, modules_by_code):
        for code, (name, is_system, is_super, grants) in ROLES.items():
            role, _ = Role.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "is_system": is_system,
                    "is_superuser_role": is_super,
                    "is_active": True,
                },
            )
            if is_super:
                # Resolved dynamically in User.get_permission_map().
                continue

            wanted = {}
            for pattern, actions in grants.items():
                for module in self._resolve(pattern, modules_by_code):
                    current = wanted.setdefault(module.id, set())
                    current.update(actions)

            for module_id, actions in wanted.items():
                module = next(
                    m for m in modules_by_code.values() if m.id == module_id
                )
                RolePermission.objects.update_or_create(
                    role=role,
                    module=module,
                    defaults={
                        "can_view": "view" in actions,
                        "can_add": "add" in actions,
                        "can_change": "change" in actions,
                        "can_delete": "delete" in actions,
                        # Only meaningful where the module supports it.
                        "can_approve": "approve" in actions and module.supports_approve,
                    },
                )
            self.stdout.write(f"  role {code}: {len(wanted)} module grants")

    def _seed_settings(self):
        base = None
        for code, name, symbol, dp, is_base in CURRENCIES:
            currency, _ = Currency.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "symbol": symbol,
                    "decimal_places": dp,
                    "is_base": is_base,
                    "is_active": True,
                },
            )
            if is_base:
                base = currency

        school = School.load()
        if not school.base_currency_id and base:
            school.base_currency = base
            school.save(update_fields=["base_currency", "updated_at"])

        from apps.attendance.models import AttendanceType

        for code, name, short, applies, absent, excluded, seq in ATTENDANCE_TYPES:
            AttendanceType.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "short_code": short,
                    "applies_to": applies,
                    "counts_as_absence": absent,
                    "is_excluded_from_rate": excluded,
                    "sequence": seq,
                    "is_active": True,
                },
            )

        for key, name, prefix, padding in SEQUENCES:
            NumberSequence.objects.get_or_create(
                key=key,
                defaults={"name": name, "prefix": prefix, "padding": padding},
            )

        # One rule per event that has a real trigger. Every channel starts OFF:
        # a school opts in to spending money on SMS, and to mailing guardians
        # automatically. Legacy shipped `notification_setting` with `is_mail`
        # already `'1'` on all five rows.
        from apps.messaging.models import NotificationEvent, NotificationRule

        for event in NotificationEvent.values:
            NotificationRule.objects.get_or_create(
                event=event,
                defaults={
                    "send_email": False,
                    "send_sms": False,
                    "send_in_app": False,
                    "is_active": False,
                },
            )

        self.stdout.write(
            f"  settings: {len(CURRENCIES)} currencies, "
            f"{len(SEQUENCES)} number sequences, "
            f"{len(ATTENDANCE_TYPES)} attendance types, "
            f"{len(NotificationEvent.values)} notification rules, "
            "school profile ready"
        )
