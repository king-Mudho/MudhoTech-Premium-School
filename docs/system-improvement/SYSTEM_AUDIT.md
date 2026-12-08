# System audit

Status: **partial**. This covers the certificates and ID-card area in depth and the
rest of the system only at inventory level. Each module's deeper audit is still a
task (ANALYSIS_REQUIRED) in `tasks.json`.

## Stack (verified)
- Backend: Django 5.2 + DRF, PostgreSQL (Docker, port 5433), Redis, Celery. Settings: `config.settings.{base,development,testing}`.
- Permissions: `HasModulePermission` with `permission_module` and `permission_action_map`; scoped throttles in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`.
- Frontend: Next.js 16.3 (Turbopack), React 19, Tailwind v4, TanStack Query. Session-cookie auth with CSRF.

## Certificates and ID cards: before this tranche
- Templates held text with `[token]` placeholders. Issuing recorded an `IssuedDocument` with a transactional serial (`numbering_service.allocate`, `select_for_update`) and frozen `rendered_body`.
- Printing was a plain HTML layout through the browser's print dialog; there was no true-size output.
- There was **no verification**: documents carried no code and could not be checked by a third party.
- Duplicate requests (for example a double-click or a network retry) issued a **second** document.
- Withdrawn learners and departed staff **could** be issued documents.
- An ID card printed whatever fields the template listed, including date of birth, address and blood group.
- The design pack was not used.

## Certificates and ID cards: after this tranche
See `IMPLEMENTATION_TRACKER.md` tranche 1.

## Billing: audit of invoicing and payments (2026-12-03)
Read: `billing/services/invoicing_service.py`, `payment_service.py`, the invoice actions in `billing/views.py`, and the billing postings in `finance/services/billing_posting_service.py`.
- Sound: receipt numbering from a sequence; payments locked before invoices in every allocation path; allocations bounded by both the receipt and the invoice; totals always recomputed from rows; foreign-currency receipts pinned to the day's rate; ledger posting inside the same transaction.
- Defects found and fixed: D-010 (cancelled invoices stayed in the ledger), D-011 (cancel raced with allocation; also in partners), D-012 (a discount could go below what was paid). Rules BR-BIL-022 and BR-BIL-023.
- PayNow (2026-12-04): read initiation, transport-facing verification, callback, reconciliation, recovery, checkout and the review queue. Sound: signed responses verified in field order and bound to the stored reference and amount; a send is recorded before the provider is called and never repeated; one receipt per attempt; disputes and refunds are held for review, never reversed automatically; guardians see only their own linked learners' attempts, with no poll URL, phone or email returned. Defect found and fixed: D-013 (a declined prompt blocked the learner's online payments for good). Rule BR-BIL-024.
- Noted, not changed: no scheduled job polls waiting attempts (`poll_attempt` and `trace_attempt` have no caller), so a lost callback needs finance to act from the review queue; a ledger error while posting a confirmed payment answers the callback with 500 rather than 503 (the confirmation is kept either way). Online checkout is off by default.
- Not yet read: receipts and allocation history in the API, and the frontend billing pages.

## Finance: audit of posting, periods and bank reconciliation (2026-12-04)
Read: `finance/services/posting_service.py`, `reconciliation_service.py`, the period endpoints in `views.py` and `serializers.py`, and the report functions' signatures in `ledger_service.py`.
- Sound: entries balanced, at least two lines, leaf accounts only, written whole in one transaction, numbered from a sequence; posted entries are reversed, never edited or deleted; reports read only posted lines by date; a reconciliation completes only at a zero difference.
- Defects found and fixed: D-014 (overlapping or edited periods), D-015 (closing raced with posting), D-016 (a reconciliation after the first could never balance). Rules BR-FIN-017 and BR-FIN-034.
- Noted, not changed: two people creating overlapping periods at the same instant are not prevented by the database (the check is in the serializer); a database exclusion constraint would need the `btree_gist` extension.
- Not yet read: `ledger_service` report arithmetic in detail, cost centres, and the frontend finance pages.

## Payroll: audit of payslip calculation and runs (2026-12-04)
Read: `payroll/services/payroll_service.py`, the run actions in `views.py`, and the leave-request entry point in `leave_service.py`.
- Sound: every figure is computed on the server (nothing accepted from the caller but who and when); percent-of-gross items resolve after earnings in a fixed order; net pay can never be negative; one payslip per person per run; the structure in force on the pay date is used; approval posts gross, deductions and net to the ledger.
- Defects found and fixed: D-017 (leave across two periods deducted twice), D-018 (former staff paid), D-019 (overlapping runs), D-020 (double approval posted twice). Rules BR-PAY-011 to BR-PAY-013; BR-PAY-009 strengthened.
- Noted, not changed: joiners and leavers are paid a full period (pro-rating is a policy decision); `joined_on` defaults to the day a record is created, so it is not used to decide eligibility.
- Not yet read: `leave_service` balances in detail, and the frontend payroll pages.

## Accounts: audit of sign-in, lockout and user administration (2026-12-04)
Read: `accounts/models.py` (User), `services/auth_service.py`, the auth views, and `services/user_admin_service.py`.
- Sound: the session is renewed at sign-in; changing a password keeps only the current session; reset tokens are stored hashed, single-use and expiring; neither sign-in nor reset reveals whether an account exists; users are deactivated, never deleted; nobody can deactivate themselves or remove their own last administrative role; role changes are audited.
- Defect found and fixed: D-021 (parallel wrong passwords lost from the failed-login count). BR-AUTH-003 strengthened.
- Noted, not changed: the client IP is taken from `X-Forwarded-For` without checking a trusted proxy, so it can be spoofed in audit records unless the deployment's proxy overwrites that header; the password-reset confirmation validates the new password without the user, so similarity-to-username checks do not run there.

## Learners: audit of admission, enrolment, transfer and promotion (2026-12-04)
Read: `learners/services/admission_service.py`, `services/enrolment_service.py`, `views.py`, and the promotion serializer.
- Sound: admission numbers come from a sequence; portal logins get a random hashed temporary password that must be changed, and provisioning locks the record so it happens once; one primary guardian per learner; one enrolment per learner per year (also a database constraint); promotion only inserts, skips inactive and already-enrolled learners, and needs the approve grant; withdrawing a learner disables their login.
- Defects found and fixed: D-022 to D-025. Rules BR-LRN-016 to BR-LRN-018.
- Noted, not changed: `set-active` reads `is_active` with `bool()`, so a form-encoded "false" counts as true (the app sends JSON, where it works); a plain PATCH on an enrolment can change its year or learner without the service's checks; no screen calls promotion yet.

## Medical: audit of alerts, clinical records and access logging (2026-12-04)
Read: `medical/services/medical_service.py`, `views.py`, `serializers.py`.
- Sound: alerts and clinical records are separate grants, and a teacher sees only severe and life-threatening alerts for this year's own pupils; every list, view and export of clinical records is logged per learner; edits to alerts and records apply the same checks as creating them; alerts and records cannot be deleted, and practitioners or allergies in use cannot be removed.
- Defects found and fixed: D-027 to D-029. Rule BR-MED-007; BR-MED-003 strengthened.
- Noted, not changed: creating a record also returns it unlogged (the writer typed it, so nothing new is disclosed); the access report shows the newest 500 rows with the full count.

## Examinations: audit of marks entry, grading and ranking (2026-12-07)
Read: `examinations/services/marks_service.py`, and where `report_card_service.py` grades.
- Sound: marks are limited to the paper's full mark and cannot be negative; an absent learner has no mark rather than a zero and is left out of averages; percentages use each paper's own full mark; only learners enrolled in the paper's class can be marked; entering marks needs the mark grant and a current subject allocation (or exam approval); report cards need a published exam of the same year.
- Defects found and fixed: D-030 (tied positions), D-031 (no grade between whole-number bands). Rules BR-EXM-011 and BR-EXM-012.
- Noted, not changed: marks can still be corrected after an exam is published (published report cards keep their frozen values, and a correction reaches them only when republished); the settings screen accepts band edges with gaps.

## Fixed assets: audit of the register, depreciation, impairment and disposal (2026-12-08)
Read: `fixedassets/services/depreciation_service.py`, `asset_service.py`, `impairment_service.py`, `models.py`.
- Sound: charges are pro-rated by days in service and capped at the residual value; one run per period across the register, with overlap checked against posted runs; posting groups by category and refuses unwired categories; acquisition, depreciation, impairment and disposal all post balanced entries; impairment only writes down and is not future-dated; disposal records proceeds and gain or loss.
- Defects found and fixed: D-070 to D-074. Rules BR-FAS-018 to BR-FAS-020. No migration (`accumulated_at_disposal` now includes impairment; its comment says so).
- Noted, not changed: a disposal can be dated in the future (several existing tests dispose on 31 December 2026); `post_run` now refuses a draft made before another run posted, so drafts must be remade in that case.

## Uniforms: audit of the shop, sales, payments and statements (2026-12-08)
Read: `uniforms/services/pos_service.py`, `catalogue_service.py`, `views.py`, `models.py`, the uniform accounts page.
- Sound: line and sale totals are computed by the service (and the line total is a database constraint); change is tendered less total; stock moves and the ledger posts in the sale's transaction; a completed sale is voided, not edited, with stock returned and the posting reversed; allocations are bounded by the payment and the sale; variants are deactivated, not deleted; voiding needs `approve`.
- Defects found and fixed: D-066 to D-069. Rule BR-UNI-009; BR-UNI-004 and BR-UNI-007 strengthened. No migration.
- Frontend: the uniform accounts statement shows the opening balance when a start date is chosen; the CSV carries it too.
- Noted, not changed: a sale with money against it cannot be voided (BR-UNI-006, tested); for a walk-in, who always pays in full, that means a walk-in sale can never be voided, and there is no refund flow.

## Inventory: audit of stock, issues and reports (2026-12-08)
Read: `inventory/services/stock_service.py`, `views.py`, `serializers.py`, `models.py`.
- Sound: direction comes from the movement kind; stock on hand is computed from movements; outbound movements lock the item; an issue and its stock movement are written together; "still out" is derived, not flagged; due and return dates are separate; adjustments need a reason and `approve`; transfers are matched pairs; movements cannot be posted directly; an item with history cannot be deleted.
- Defects found and fixed: D-061 to D-065. Rules BR-INV-008 to BR-INV-010; BR-INV-003 and BR-INV-006 strengthened. No migration.
- Noted, not changed: the stock report values stock at each item's current unit cost, not the cost it was received at.

## School settings: audit of years, terms, currencies, grading and numbering (2026-12-07)
Read: `schoolsettings/models.py`, `views.py`, `serializers.py`, `services/numbering_service.py`, and what refers to years, terms and currencies.
- Sound: one current year, term, base currency and default scale (database constraints, refused cleanly as 400); terms sit inside their year and do not overlap; grade bands do not overlap; numbers are allocated under a row lock; the logo is checked and re-encoded; only the super admin can delete settings.
- Defects found and fixed: D-056 to D-060. Rules BR-SYS-002 to BR-SYS-004; BR-BIL-002 and BR-EXAM-001 strengthened. No migration.
- Behaviour change: on the Academic Years & Terms page, "Set current" on a term of another year now also makes that year current.
- Noted, not changed: the current year or term can still be deleted when nothing uses it, leaving none current.

## Academics: audit of classes, allocations and the timetable (2026-12-07)
Read: `academics/services/structure_service.py`, `timetable_service.py`, `views.py`, `serializers.py`, and the "mine" filters that call `own_class_sections`.
- Sound: class levels are created with their sections atomically; names and subject codes are unique; allocations and class teachers are per year; timetable slots check start before end and teacher, class and room clashes on create.
- Defects found and fixed: D-052 to D-055. BR-ACAD-002, 009, 011 and 013 strengthened. No migration.
- Noted, not changed: removing a class level still removes its unused sections (BR-ACAD-003, preserved from legacy).

## Homework: audit of setting, marking and submissions (2026-12-07)
Read: `homework/services/homework_service.py`, `views.py`, `submission_views.py`, `storage.py`, `serializers.py`, the seed grants.
- Sound: the subject must be allocated to the class when homework is set; due dates cannot precede assigned dates (also a database constraint); one evaluation per learner; the sheet and evaluations are scoped to the homework's own year; submissions are one per learner, stored outside public media, downloadable only by the learner or a reviewer, and uploads are type and size checked.
- Defects found and fixed: D-047 to D-051. Rules BR-HW-007 and BR-HW-008; BR-HW-005 and BR-HW-006 strengthened. Migration `homework.0003` gives `approve` on homework evaluation to roles with full rights on it.
- Policy point for the school: a cover teacher needs an allocation for the class and subject, or `approve` on homework evaluation, to set or mark its homework.
- Noted, not changed: the evaluation sheet and evaluation list (view grant) still show any class to any teacher; marks can be changed after the due date.

## Messaging: audit of notices, campaigns and delivery (2026-12-07)
Read: `messaging/services/` (audience, announcement, campaign, gateways), `views.py`, `serializers.py`, `tasks.py`, the notice board screen. Tests ran on the test settings only; no message left the machine.
- Sound: sending needs `approve`; a draft is locked once queued; recipients are deduplicated by person and by address; every recipient's outcome is recorded; gateway errors are caught per recipient; the inbox and read marks are the user's own; channel settings hold no credentials.
- Defects found and fixed: D-043 (class audiences reached earlier years' classes), D-044 (teachers could manage notices posted to them), D-045 (edits skipped the posting rules), D-046 (a campaign could be sent twice). Rules BR-MSG-009 and BR-MSG-010; BR-MSG-007 strengthened. The board now shows Readership and Take down only where the reader may use them.
- Noted, not changed: with no current academic year set, class audiences reach nobody; a campaign whose worker dies mid-run stays "sending" and is re-sent by hand from its failure list.

## Staff: audit of onboarding, roles and leaving (2026-12-07)
Read: `staff/services/staff_service.py`, `views.py`, `serializers.py`, the seed grants, the staff screens.
- Sound: employee IDs are unique and allocated; onboarding creates the login and profile together with a random password that must be changed; departments and designations in use cannot be deleted; staff are soft-deleted.
- Defects found and fixed: D-039 (HR could grant any role, Super Admin included), D-040 (deleting staff left the login on), D-041 (editing "serving" bypassed the login), D-042 (set-active misread "false", crashed on bad dates, allowed self-lockout, was not audited). Rule BR-STF-007; BR-STF-006 strengthened. The staff screens now show the role picker only to account administrators.
- Decision needed, not changed: the Librarian and School Nurse roles hold read access to staff profiles (an existing test says the librarian needs it to look up borrowers), and that read covers each person's date of birth, marital status, home addresses, emergency contact and uploaded documents. Listed as B-14.

## Discipline: audit of incidents, actions and reports (2026-12-07)
Read: `discipline/services/discipline_service.py`, `views.py`, `serializers.py`, the seed grants.
- Sound: severity defaults from the type; serious and critical incidents need an outcome to close; closing and withdrawing need `approve` (teachers hold view and add only); actions accumulate; withdrawn reports keep the row and the reason; incident types in use cannot be deleted.
- Defects found and fixed: D-035 (closed incidents could be edited), D-036 (edits skipped the logging checks), D-037 (future-dated actions, resolutions and guardian notices), D-038 ("my classes" ignored the year). Rules BR-DIS-007 and BR-DIS-008; BR-DIS-005 strengthened.
- Decision needed, not changed: a teacher (view on incidents, view on discipline reports) sees every incident in the school, can open any learner's full behaviour record, and can log an incident for any learner; "my classes" is a filter they choose, not a limit. An existing test (`test_a_teacher_sees_only_their_own_classes`) asserts the whole-school view, so changing it would change a requirement the school set. Listed as B-13.

## Attendance: audit of registers, holidays and the class report (2026-12-07)
Read: `attendance/services/attendance_service.py`, `views.py`, the register and report screens.
- Sound: one mark per learner per day, re-marking corrects it (BR-ATT-002); learners from another class are refused (BR-ATT-003); a guardian is told once, only when a learner newly becomes absent; holiday marks are left out of rates in analytics.
- Defects found and fixed: D-032 (any teacher could take any class's register), D-033 (withdrawn learners could be marked), D-034 (holidays counted as present in the daily report). Rule BR-ATT-008; BR-ATT-003 and BR-ATT-005 strengthened. Migration `attendance.0002` marks learner attendance as supporting `approve` and gives it to roles with full rights on the module (administrators), so they can still cover any class.
- Policy point for the school: a cover teacher now needs either an assignment to the class (class teacher or subject allocation) or the `approve` right on learner attendance.
- Noted, not changed: the daily class report (counts only, no names) is still open to any holder of the report grant.

## Known pre-existing test failures (baseline, 2026-12-03)
See `TEST_RESULTS.md`. None are in the certificates app.
