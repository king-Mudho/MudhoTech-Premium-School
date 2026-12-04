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
