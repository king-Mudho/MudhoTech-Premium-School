# Defect register

| ID | Found | Area | Defect | Status |
|---|---|---|---|---|
| D-001 | 2026-12-03 | certificates | Duplicate issue requests created two documents | FIXED (BR-CRT-009) |
| D-002 | 2026-12-03 | certificates | Withdrawn learners and departed staff could be issued documents | FIXED (BR-CRT-010) |
| D-003 | 2026-12-03 | certificates | Issued documents could not be verified by third parties | FIXED (BR-CRT-008) |
| D-004 | 2026-12-03 | core/backup | 5 `test_backup` tests fail when `POSTGRES_CLIENT_BIN` points at a folder that does not exist on this machine | OPEN, environmental |
| D-005 | 2026-12-03 | helpdesk | `test_log_a_complaint` fails on 2026-12-03 with `due_before_received`: the test's fixed due date is now in the past | OPEN, date-dependent test; not caused by this work |
| D-006 | 2026-12-03 | frontend dev | `next dev` served 404 for every route after an earlier crash | Resolved by clearing the generated `.next/dev` cache |
| D-007 | 2026-12-03 | certificates UI | The issue preview card was hidden for designed templates with no wording | FIXED |
| D-008 | 2026-12-03 | certificates | Designed certificates using the design's wording saved an empty `rendered_body`, which hid Print | FIXED: the wording is frozen at issue; Print also shows when artwork exists |
| D-009 | 2026-12-03 | certificates UI | The design title did not follow a change of design | FIXED |
