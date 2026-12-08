# Defect register

| ID | Found | Area | Defect | Status |
|---|---|---|---|---|
| D-001 | 2026-12-03 | certificates | Duplicate issue requests created two documents | FIXED (BR-CRT-009) |
| D-002 | 2026-12-03 | certificates | Withdrawn learners and departed staff could be issued documents | FIXED (BR-CRT-010) |
| D-003 | 2026-12-03 | certificates | Issued documents could not be verified by third parties | FIXED (BR-CRT-008) |
| D-004 | 2026-12-03 | core/backup | 5 `test_backup` tests fail when `POSTGRES_CLIENT_BIN` points at a folder that does not exist on this machine | FIXED (a525aa9): the tests clear the setting themselves; the local `.env` still needs its path updated for real backups |
| D-005 | 2026-12-03 | helpdesk | `test_log_a_complaint` fails on 2026-12-03 with `due_before_received`: the test's fixed due date is now in the past | FIXED (a525aa9): the due date is a week after today |
| D-006 | 2026-12-03 | frontend dev | `next dev` served 404 for every route after an earlier crash | Resolved by clearing the generated `.next/dev` cache |
| D-007 | 2026-12-03 | certificates UI | The issue preview card was hidden for designed templates with no wording | FIXED |
| D-008 | 2026-12-03 | certificates | Designed certificates using the design's wording saved an empty `rendered_body`, which hid Print | FIXED: the wording is frozen at issue; Print also shows when artwork exists |
| D-009 | 2026-12-03 | certificates UI | The design title did not follow a change of design | FIXED |
| D-010 | 2026-12-03 | billing/finance | With auto-posting on, cancelling an invoice left its posting (and any discount or charge) in Accounts Receivable, so the receivable control overstated what learners owe | FIXED (BR-BIL-023) |
| D-011 | 2026-12-03 | billing, partners | Cancelling an invoice did not lock it, so a payment allocated at the same moment could land on a cancelled invoice | FIXED (BR-BIL-023; the same lock added to partner invoices) |
| D-012 | 2026-12-03 | billing | A discount could bring an invoice's total below what had been paid, leaving paid money allocated to nothing; a percent discount used the caller's possibly stale copy of the invoice | FIXED (BR-BIL-022) |
| D-013 | 2026-12-04 | billing/PayNow | A declined or cancelled EcoCash prompt left the attempt pending for ever: the signed cancelled status was ignored, checkout then refused every new online payment for that learner (for all guardians), and the review queue did not list it. No job polls waiting attempts, so a lost callback had the same effect | FIXED (BR-BIL-024; migration `billing.0013`) |
| D-014 | 2026-12-04 | finance | Fiscal periods could overlap, and a closed period's dates could be edited, so postings could land in an open period covering days that had been closed | FIXED (BR-FIN-017) |
| D-015 | 2026-12-04 | finance | A period could be closed while an entry was being posted into it (no lock) | FIXED (BR-FIN-017) |
| D-016 | 2026-12-04 | finance | Bank reconciliation counted lines cleared on an earlier statement as outstanding, and they cannot be cleared twice, so the second month's reconciliation of any account could never balance | FIXED (BR-FIN-034) |
| D-017 | 2026-12-04 | payroll | Unpaid leave crossing into the next pay period was deducted in full in both periods | FIXED (BR-PAY-011) |
| D-018 | 2026-12-04 | payroll | A whole-staff pay run included staff who had already left, paying them again if a salary structure remained | FIXED (BR-PAY-012) |
| D-019 | 2026-12-04 | payroll | Overlapping pay runs were allowed (only identical periods were refused), so the same days could be paid twice | FIXED (BR-PAY-013) |
| D-020 | 2026-12-04 | payroll | Approving a run twice at the same moment posted the payroll to the ledger twice (reproduced in a test) | FIXED (BR-PAY-009 locking) |
| D-021 | 2026-12-04 | accounts | Failed sign-ins were counted on the in-memory copy of the user, so wrong passwords tried in parallel overwrote each other's count (5 at once counted as 1) and the lockout could be outrun | FIXED (BR-AUTH-003 strengthened) |
| D-022 | 2026-12-04 | learners | Promoting two classes into one (for example 4 A and 4 B into 5 A) failed with a server error, and promoted nobody, whenever the two classes shared a roll number | FIXED (BR-LRN-016) |
| D-023 | 2026-12-04 | learners | A promotion mapping to a class that does not exist failed with a server error instead of a message | FIXED (BR-LRN-016) |
| D-024 | 2026-12-04 | learners | Transferring a learner onto a roll number already used in the new class failed with a server error | FIXED (BR-LRN-017) |
| D-025 | 2026-12-04 | learners | Deleting a learner left them active with a working portal login | FIXED (BR-LRN-018) |
| D-026 | 2026-12-04 | analytics | The dashboard's "Outstanding" fees summed invoice totals across a join to their payment allocations, so an invoice paid in parts was counted once per payment (300 invoiced, paid 100 + 50, showed 450 outstanding instead of 150) | FIXED (BR-BI-001 strengthened) |
| D-027 | 2026-12-04 | medical | The staff alert list filtered by class (or "mine") matched any enrolment ever, so a class's list showed alerts for learners who were in it in earlier years | FIXED (BR-MED-007) |
| D-028 | 2026-12-04 | medical | A learner who had left stayed on the staff alert list | FIXED (BR-MED-007) |
| D-029 | 2026-12-04 | medical | Editing a clinical record returned the whole record without logging the read | FIXED (BR-MED-003 strengthened; migration `medical.0002`) |
| D-030 | 2026-12-07 | examinations | Learners on the same percentage were given different class positions (1st and 2nd) by list order | FIXED (BR-EXM-011) |
| D-031 | 2026-12-07 | examinations | With grade bands typed as whole numbers (B 70-79, A 80-100), a percentage such as 79.5 matched no band and the report showed no grade; report cards round to one decimal place, so this happens in practice | FIXED (BR-EXM-012) |
| D-032 | 2026-12-07 | attendance | Any teacher with the register grant could open and save any class's register, and saving an absence sends the guardian a notice, so a teacher could record absences, and trigger messages, for pupils they do not teach | FIXED (BR-ATT-008; migration `attendance.0002`) |
| D-033 | 2026-12-07 | attendance | A withdrawn learner's enrolment could still be marked, and was included when a class was marked as a holiday | FIXED (BR-ATT-003 strengthened) |
| D-034 | 2026-12-07 | attendance | The daily class report counted holiday marks as present, so a holiday showed the whole class present at 100% | FIXED (BR-ATT-005 strengthened) |
| D-035 | 2026-12-07 | discipline | A resolved or withdrawn incident could still be edited through the API, so a settled record could be rewritten, and a minor incident closed without an outcome could be raised to critical, leaving a critical incident closed with no outcome | FIXED (BR-DIS-007) |
| D-036 | 2026-12-07 | discipline | Editing an open incident skipped the checks made when it was logged: it could be dated in the future or after its own actions, or moved to a retired incident type | FIXED (BR-DIS-007) |
| D-037 | 2026-12-07 | discipline | Actions, resolutions and guardian notices could be dated in the future, though the incident itself could not | FIXED (BR-DIS-008) |
| D-038 | 2026-12-07 | discipline | "My classes" matched the class-section in any year, so a teacher who had Grade 4 A last year saw this year's Grade 4 A incidents as their own | FIXED (BR-DIS-005 strengthened) |
| D-039 | 2026-12-07 | staff | Anyone with the staff grant (the HR Officer role) could give any staff member any role, Super Admin included, on the staff screen or while onboarding, with no account-administration right and no audit record; an HR officer could make themselves Super Admin | FIXED (BR-STF-007) |
| D-040 | 2026-12-07 | staff | Deleting a staff record left their login working | FIXED (BR-STF-006 strengthened) |
| D-041 | 2026-12-07 | staff | Editing a staff record could set "serving" off without closing the login, or back on while the login stayed closed | FIXED (BR-STF-006 strengthened) |
| D-042 | 2026-12-07 | staff | Set-active read the text "false" as true, a malformed leaving date caused a server error, an administrator could switch off their own login, and nothing recorded who switched a login off | FIXED (BR-STF-006 strengthened) |
| D-043 | 2026-12-07 | messaging | A message or notice to a class's learners or guardians also reached everyone who had been in that class in earlier years, because promotion keeps last year's enrolment active | FIXED (BR-MSG-009) |
| D-044 | 2026-12-07 | messaging | A teacher could edit, take down, or see the readership of any notice posted to them, such as the head's all-staff notice, not only their own | FIXED (BR-MSG-010) |
| D-045 | 2026-12-07 | messaging | Editing a notice skipped the posting rules, so it could be set to come down before it went up | FIXED (BR-MSG-010) |
| D-046 | 2026-12-07 | messaging | Two workers that picked up the same queued campaign could both send it, because the status check and the switch to "sending" were separate steps | FIXED (BR-MSG-007 strengthened) |
| D-047 | 2026-12-07 | homework | Only a superuser could review another class's submissions: the rule needed `approve` on homework evaluation, which the module did not support, so administrators were refused | FIXED (BR-HW-008; migration `homework.0003`) |
| D-048 | 2026-12-07 | homework | Reviewing submissions was limited to the subject's teacher, but any teacher could set, edit, delete or mark homework for any class and subject | FIXED (BR-HW-007) |
| D-049 | 2026-12-07 | homework | An edit could move homework to a subject the class is not taught, or move marked and submitted homework to another class or year, away from the learners who did it | FIXED (BR-HW-006 strengthened) |
| D-050 | 2026-12-07 | homework | A withdrawn learner, left off the marking sheet, could still be marked | FIXED (BR-HW-005 strengthened) |
| D-051 | 2026-12-07 | homework | The homework report failed with a server error on a malformed date | FIXED |
| D-052 | 2026-12-07 | academics | Removing a class-section in use was checked only against allocations and class teachers: with learners, exams or homework it failed with a server error, and its downloads were silently deleted | FIXED (BR-ACAD-011 strengthened) |
| D-053 | 2026-12-07 | academics | A refused class level edit still saved the new name and order | FIXED (BR-ACAD-002 strengthened) |
| D-054 | 2026-12-07 | academics | Editing an allocation's teacher skipped the timetable clash checks, so a teacher could be double-booked | FIXED (BR-ACAD-013 strengthened) |
| D-055 | 2026-12-07 | academics | "My classes" included classes taught in earlier years (academics list, and the medical, dormitory, sport and transport "mine" filters) | FIXED (BR-ACAD-009 strengthened) |
| D-056 | 2026-12-07 | schoolsettings | Deleting an academic year, term or currency in use failed with a server error; deleting a year used only by subject allocations and class teachers silently deleted them | FIXED (BR-SYS-002) |
| D-057 | 2026-12-07 | schoolsettings | A year's dates could be edited so its terms fell outside it | FIXED (BR-SYS-003) |
| D-058 | 2026-12-07 | schoolsettings | A document number counter could be wound back, re-issuing receipt, invoice and payslip numbers already in use | FIXED (BR-BIL-002 strengthened) |
| D-059 | 2026-12-07 | schoolsettings | The current term could belong to a year that was not current, and moving the year left the old term current | FIXED (BR-SYS-004) |
| D-060 | 2026-12-07 | schoolsettings | Grade bands outside 0 to 100 per cent were accepted | FIXED (BR-EXAM-001 strengthened) |
| D-061 | 2026-12-08 | inventory | Stock could go negative on a date: an issue backdated before the stock arrived, or one covered only by a future-dated receipt, was accepted | FIXED (BR-INV-003 strengthened, BR-INV-008) |
| D-062 | 2026-12-08 | inventory | Returning the same issue twice from an older copy (a double click, or two clerks) put the stock back twice | FIXED (BR-INV-006 strengthened) |
| D-063 | 2026-12-08 | inventory | Stock could be issued to staff who had left, and received into a closed store | FIXED (BR-INV-009) |
| D-064 | 2026-12-08 | inventory | Deleting a store or category with stock history failed with a server error | FIXED (BR-INV-010) |
| D-065 | 2026-12-08 | inventory | A non-numeric store, category or item filter on the stock report or ledger failed with a server error | FIXED |
| D-066 | 2026-12-08 | uniforms | Completing a sale twice from an older copy (a double click, or two tills) sold the stock twice and posted the ledger twice; a second void failed with a server error | FIXED (BR-UNI-009) |
| D-067 | 2026-12-08 | uniforms | A sale dated before its stock arrived failed with a server error on completion; a sale could be dated in the future | FIXED (BR-UNI-004 strengthened) |
| D-068 | 2026-12-08 | uniforms | A learner's statement from a date ignored what was owed before it, so its closing balance was wrong | FIXED (BR-UNI-007 strengthened) |
| D-069 | 2026-12-08 | uniforms | A non-numeric store, product or learner filter on the stock, statement or sales reports failed with a server error | FIXED |
| D-070 | 2026-12-08 | fixedassets | Disposing of an impaired asset ignored the impairment: the loss already recognised was counted again, and the impairment was left in accumulated depreciation | FIXED (BR-FAS-018) |
| D-071 | 2026-12-08 | fixedassets | The asset register and the depreciation preview showed impaired assets at their un-impaired book value | FIXED (BR-FAS-018) |
| D-072 | 2026-12-08 | fixedassets | Reducing-balance depreciation was charged on the value before impairment | FIXED (BR-FAS-018) |
| D-073 | 2026-12-08 | fixedassets | Posting a depreciation run twice from an older copy charged it twice; two overlapping drafts could both be posted, charging the same days twice | FIXED (BR-FAS-019) |
| D-074 | 2026-12-08 | fixedassets | Disposing of an asset twice from an older copy failed with a server error; a disposal could be dated inside depreciation already posted | FIXED (BR-FAS-019, BR-FAS-020) |
