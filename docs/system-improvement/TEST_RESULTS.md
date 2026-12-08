# Test results

## Backend, full suite (pytest, serial, development machine)
| Run | Passed | Skipped | Failed | Notes |
|---|---|---|---|---|
| Baseline before tranche 1 | — | — | 6 | 5 x `core/test_backup` (no PostgreSQL client folder, environmental), 1 x `helpdesk::test_log_a_complaint` (date-dependent) |
| After tranche 1 | 2827 | 9 | 6 | **The same 6 failures; nothing new** |
| After logo/signatures and design review (2026-12-03) | 2924 | 9 | 6 | **The same 6 failures; nothing new** |
| After the ID-card front/back editor (2026-12-03) | 2958 | 9 | 6 | **The same 6 failures; nothing new** (first recorded as 2975 by a miscount; corrected) |
| After the card preview and copy fixes (2026-12-03) | 2963 | 9 | 6 | **The same 6 failures; nothing new** |
| After issuer notes and whole-class issuing (2026-12-03) | 2967 | 9 | 6 | **The same 6 failures; nothing new** |
| After fixing T-DEF-04 and T-DEF-05 (2026-12-03) | 2973 | 9 | 0 | **No failures.** The 6 known failures now pass; no assertion was changed |
| After the billing audit fixes (2026-12-03) | 2979 | 9 | 0 | **No failures.** 6 new tests (BR-BIL-022, BR-BIL-023) |
| After the PayNow fix (2026-12-04) | 2984 | 9 | 0 | **No failures.** 5 new tests (BR-BIL-024) |
| After the finance fixes and the Educlass theme (2026-12-04) | 2991 | 9 | 0 | **No failures.** 7 new tests (BR-FIN-017, BR-FIN-034). An earlier run that day was invalid: a second pytest run was started against the same test database while it ran |
| After the payroll fixes (2026-12-04) | 2997 | 9 | 0 | **No failures.** 6 new tests (BR-PAY-009, 011 to 013) |
| After the accounts lockout fix (2026-12-04) | 2999 | 9 | 0 | **No failures.** 2 new tests (BR-AUTH-003) |
| After the learners fixes (2026-12-04) | 3003 | 9 | 0 | **No failures.** 4 new tests (BR-LRN-016 to 018) |
| After the analytics breakdowns and charts (2026-12-04) | 3015 | 9 | 0 | **No failures.** 12 new tests (BR-BI-006 to 008, D-026) |
| After the medical fixes (2026-12-04) | 3018 | 9 | 0 | **No failures.** 3 new tests (BR-MED-003, BR-MED-007) |
| After the examinations fixes (2026-12-07) | 3021 | 9 | 0 | **No failures.** 3 new tests (BR-EXM-011, BR-EXM-012) |
| After the attendance fixes (2026-12-07) | 3025 | 9 | 0 | **No failures.** 4 new tests (BR-ATT-008, BR-ATT-003, BR-ATT-005) |
| After the discipline fixes (2026-12-07) | 3029 | 9 | 0 | **No failures.** 4 new tests (BR-DIS-005, BR-DIS-007, BR-DIS-008) |
| After the staff fixes (2026-12-07) | 3033 | 9 | 0 | **No failures.** 4 new tests (BR-STF-006, BR-STF-007) |
| After the messaging fixes (2026-12-07) | 3037 | 9 | 0 | **No failures.** 4 new tests (BR-MSG-007, BR-MSG-009, BR-MSG-010) |
| After the homework fixes (2026-12-07) | 3042 | 9 | 0 | **No failures.** 5 new tests (BR-HW-005 to 008, D-051) |
| After the academics fixes (2026-12-07) | 3046 | 9 | 0 | **No failures.** 4 new tests (BR-ACAD-002, 009, 011, 013) |
| After the school settings fixes (2026-12-07) | 3052 | 9 | 0 | **No failures.** 6 new tests (BR-SYS-002 to 004, BR-BIL-002, BR-EXAM-001) |
| After the inventory fixes (2026-12-08) | 3058 | 9 | 0 | **No failures.** 6 new tests (BR-INV-003, 006, 008 to 010, D-065) |
| After the uniforms fixes (2026-12-08) | 3063 | 9 | 0 | **No failures.** 5 new tests (BR-UNI-004, 007, 009, D-069) |
| After the fixed assets fixes (2026-12-08) | 3070 | 9 | 0 | **No failures.** 7 new tests (BR-FAS-018 to 020) |

## Certificates app
121 tests pass, including 43 new ones in `apps/certificates/tests/test_designs.py`:
- all 12 certificate designs, sample and issued;
- all 4 card designs, front and back;
- the QR code rasterised and decoded with zxing-cpp to the exact verify URL;
- escaping, shrink-to-fit and the `text_too_long` refusal;
- 6 sanitiser refusal cases;
- frozen artwork and hash, the design's default wording, and privacy on designed cards;
- the plain layout unchanged, eligibility, the audience check, idempotency and token uniqueness;
- verification: valid, revoked, expired and unknown, the 429 rate limit, initials-only disclosure and no-store;
- catalogue and artwork permissions, and the preview SVG.

No existing test was changed. One existing assertion (`test_issue_an_id_card`) exposed that plain templates' `rendered_design` was gaining keys; the code was fixed, not the test.

## Logo and signatures (T-CRT-13)
`apps/certificates/tests/test_branding.py`: 13 pass (re-encoding drops EXIF, SVG/GIF/empty refused, size limits, white to transparent and trim, signature elements need a signatory, active signature drawn and recorded, withdrawn signatory blocks use and issuing while earlier artwork keeps it, in-use signatory cannot be deleted, low-resolution warning, signatory API incl. 403 for teachers, logo upload sanitised and raw logo PATCH ignored). `apps/certificates` and `apps/schoolsettings` together: all pass. No existing test changed.

## Design review (T-CRT-14)
`apps/certificates/tests/test_lifecycle.py`: 17 pass (drafts cannot issue, single or batch, certificates or cards; full review path; no self-approval including by an editor of the version; returning needs a reason; steps only from the right status; empty designs cannot be submitted; printing changes reset to draft, renames do not, unchanged saves record nothing; status and is_active cannot be set through save or PATCH; retiring keeps issued documents; in-review cannot be retired; review API and history; approve right enforced; seed offers approve; the upgrade migration marks existing designs approved; one design per event).

Existing tests: no assertion changed. Setups that issue documents now make their design approved first, the new precondition (`status="approved"` on fixtures, or `approved(...)` from conftest): conftest `transfer_template`, `staff_template`, `learner_card`; test_designs `designed_certificate`, `designed_card` and one inline design; test_layouts `layout_template` and one inline design; test_branding two templates. Certificates app: 180 existing + 17 new pass.

## ID-card front/back editor (T-ED-01, cards), 2026-12-03
`apps/certificates/tests/test_card_layouts.py`: 32 pass (CR80 pages in both orientations; every card start draws both sides cleanly with sample and long-name values; private details cannot be printed; only cards have a back and a photo; one photo, one code and unique ids across both sides; card code size and 3 mm margin; pack artwork only on landscape cards; a layout's kind never changes; templates take only their own kind; issuing a layout card with a photo and a decoded QR; no private details on a layout card; a card without a photo issues with a warning; staff cards show the employee ID; a name that cannot fit refuses to issue; a layout used by a card template cannot be deleted; the card layout API; certificate layouts unchanged). Certificates and schoolsettings apps pass with no existing assertion changed. Frontend: tsc and eslint clean.

Browser: created a TEST card layout, edited the back, saw side-labelled checks, saved version 2, and pinned a draft TEST card design to it. Issuing and printing a layout card were not checked in the browser (B-11 blocks approving the TEST design with one administrator); the portrait print sheet is type-checked only. Full backend suite afterwards: 2958 passed, 9 skipped, the same 6 known failures.

Follow-up fixes (card preview on the Issue page, readable warnings, copying keeps the kind): 5 more backend tests in `test_card_layouts.py` (37 pass) and 8 node tests in `tests/card-sheet-layout.test.mjs` (frontend `npm test` 17/17). Full backend suite: 2963 passed, 9 skipped, the same 6 known failures.

Issuer notes and whole-class issuing (BR-CRT-027): 4 more tests in `test_card_layouts.py` (41 pass); certificates app passes with no existing assertion changed. Full backend suite: 2967 passed, 9 skipped, the same 6 known failures. Browser: the whole-class switch, class count, confirmation text, and cancelling issues nothing; the result panel after a real batch was not exercised (it would issue to real dev learners).

Maintenance (T-DEF-04, T-DEF-05): the helpdesk test now sets its due date a week after today instead of a fixed date that had passed. The backup tests no longer take `POSTGRES_CLIENT_BIN` from the developer's `.env`: an autouse fixture sets it to empty (tools from PATH), and the tests about that setting still set it themselves. No assertion changed. `test_backup.py`: 34 pass, 8 skip (the real-database drills need `pg_*` tools on PATH). Full backend suite: 2973 passed, 9 skipped, 0 failed.

Billing audit (D-010 to D-012): 6 new tests, 3 in `billing/tests/test_billing.py`, 1 in `test_allocation_concurrency.py`, 2 in `finance/tests/test_billing_integration.py`. Three of them failed before the fix. The concurrency test can pass by chance without the lock and guards against regressions. Billing, finance and partners: 459 passed. Full backend suite: 2979 passed, 9 skipped, 0 failed. No existing assertion changed.

PayNow (D-013, BR-BIL-024): 5 new backend tests (checkout journey for "Cancelled" and "Failed", reconciliation after a cancellation, and the review queue) and 1 node test; 4 of the backend tests failed before the fix. Billing app: 251 passed. Frontend `npm test`: 18/18; `tsc` clean. Migration `billing.0013` applied to the dev database; `makemigrations --check` clean. Full backend suite: 2984 passed, 9 skipped, 0 failed.

Finance (D-014 to D-016): 7 new tests (4 period rules through the API, 1 close-versus-post concurrency test, 2 multi-month bank reconciliations); 6 failed before the fix (the concurrency test can pass by chance). Finance app: 130 passed. Full backend suite: 2991 passed, 9 skipped, 0 failed. The Educlass theme (ADR-014) changes CSS tokens only; checked in the browser on the dashboard and invoices pages with no new console errors.

Payroll (D-017 to D-020): 6 new tests, 5 in `test_payroll.py` and 1 in `test_run_concurrency.py`; 4 failed on the original code, including the concurrency test (both approvals succeeded). Payroll app: 103 passed. Full backend suite: 2997 passed, 9 skipped, 0 failed.

Accounts (D-021): 2 new tests in `test_auth.py`, one with stale copies of the user and one with 5 wrong passwords in parallel threads (it counted 1 of 5 on the original code). Accounts app: 114 passed, 1 skipped. Full backend suite: 2999 passed, 9 skipped, 0 failed.

Learners (D-022 to D-025): 4 new API tests in `test_api.py`; all 4 failed on the original code (three server errors and a login left active). One existing test, `test_unmapped_classes_are_left_alone`, shaped the fix: only target classes someone is promoted into are checked. Learners app: 133 passed. Full backend suite: 3003 passed, 9 skipped, 0 failed.

Analytics (BR-BI-006 to 008, D-026): 12 new tests in `test_breakdown.py`. The outstanding-fees test failed on the original code (450 instead of 150). The parity test listing the analytics service files now includes `breakdown_service.py`; its purpose (no dead duplicate copies) is unchanged. Analytics app: all pass. Full backend suite: 3015 passed, 9 skipped, 0 failed. Frontend: `npm test` 18/18, `tsc` and eslint clean on the changed files. Browser-checked on the dev data: dashboard charts and hover readout, the globe at 789 and 1280 px, drill from Form 1 to its classes, all five measures, no new console errors.

Medical (D-027 to D-029): 3 new tests in `medical/tests/test_api.py`; all 3 failed on the original code. Medical app: all pass. Migration `medical.0002` (choices only) applied to the dev database; `makemigrations --check` clean. Full backend suite: 3018 passed, 9 skipped, 0 failed.

Examinations (D-030, D-031): 3 new tests in `test_marks.py`; the tie and the whole-number-band tests failed on the original code, and the third (a real gap still gives no grade) passes on both, as a guard. Examinations app: all pass. Full backend suite: 3021 passed, 9 skipped, 0 failed.

Attendance (D-032 to D-034): 4 new tests in `attendance/tests/test_api.py`; the other-class, withdrawn-learner and holiday tests failed on the original code, and the subject-teacher test passes on both, as a guard. `test_teacher_can_take_a_register` now makes the teacher the class teacher first (its assertion is unchanged). Migration `attendance.0002` applied to the dev database; `makemigrations --check` clean. Attendance app: all pass. Full backend suite: 3025 passed, 9 skipped, 0 failed.

Discipline (D-035 to D-038): 4 new tests in `discipline/tests/test_api.py`; all 4 failed on the original code. No existing test changed. Discipline app: all pass. Full backend suite: 3029 passed, 9 skipped, 0 failed.

Staff (D-039 to D-042): 4 new tests in `staff/tests/test_api.py`; all 4 failed on the original code. No existing test changed. Staff app: all pass. Frontend: tsc, eslint and `npm test` (18/18) clean. Full backend suite: 3033 passed, 9 skipped, 0 failed.

Messaging (D-043 to D-046): 4 new tests in `messaging/tests/test_api.py`; all 4 failed on the original code. No existing test changed. Run on the test settings; no message left the machine. Messaging app: all pass. Frontend: tsc, eslint and `npm test` (18/18) clean. Full backend suite: 3037 passed, 9 skipped, 0 failed.

Homework (D-047 to D-051): 5 new tests in `homework/tests/test_api.py`; all 5 failed on the original code. No existing test changed. Migration `homework.0003` applied to the dev database; `makemigrations --check` clean. Homework app and the portal tests: all pass. Full backend suite: 3042 passed, 9 skipped, 0 failed.

Academics (D-052 to D-055): 4 new tests in `academics/tests/test_api.py`; all 4 failed on the original code. One existing fixture changed: the dormitory tests' `year` (2026) is now `is_current=True`, as the medical, sport and transport fixtures already were. Two dormitory tests relied on "my classes" counting a year not flagged current; their assertions are unchanged. Academics, medical, dormitory, sport and transport apps: all pass. Full backend suite: 3046 passed, 9 skipped, 0 failed.

School settings (D-056 to D-060): 6 new tests in `schoolsettings/tests/test_settings.py`; all 6 failed on the original code. No existing test changed. Schoolsettings, currency, examinations and legacy apps: all pass. Full backend suite: 3052 passed, 9 skipped, 0 failed.

Inventory (D-061 to D-065): 6 new tests in `inventory/tests/test_stock.py` and `test_api.py`; all 6 failed on the original code. One existing test changed its dates, not its assertion: `test_overdue_is_counted_from_the_due_date` issued a projector in January 2020, before the fixture's stock arrived on 1 March 2026, which BR-INV-003 now refuses; it now issues on 2 March 2026 and still asserts 12 days overdue. Inventory, uniforms and fixed assets apps: all pass. Full backend suite: 3058 passed, 9 skipped, 0 failed.

Uniforms (D-066 to D-069): 5 new tests in `uniforms/tests/test_pos.py` and `test_api.py`; all 5 failed on the original code. No existing test changed. Uniforms and inventory apps: all pass. Frontend: tsc, eslint and `npm test` (18/18) clean. Full backend suite: 3063 passed, 9 skipped, 0 failed.

Fixed assets (D-070 to D-074): 7 new tests in `fixedassets/tests/test_depreciation.py`; all 7 failed on the original code. No existing test changed. Fixed assets, finance and reporting apps: all pass. Full backend suite: 3070 passed, 9 skipped, 0 failed.

## Frontend
- `node --test`: 9/9 pass.
- `tsc --noEmit`: clean.
- `eslint` on the changed areas: clean.

## Browser checks
- `/verify/<unknown>` shows "No matching document".
- `/verify/<token of the dev document>` shows "Genuine and current", initials only.
- Designs page, signed in: both pickers render the real pack samples (13 certificate tiles including plain; learner cards show only the 2 student designs). Choosing a design shows the title field and the design's own wording, and hides the plain-only fields. The title follows the chosen design (bug found and fixed during this check).
- Issue page, with your agreement, using test records in the dev database (templates "TEST design check (certificate)" and "TEST design check (card)"; CERT000002 and IDC000001 issued to ADM00001):
  - The preview shows the SAMPLE artwork with the learner's name.
  - Issuing gives artwork carrying the serial, the verify link and a QR code, with no SAMPLE marking.
  - Print builds an A4-landscape region with the image at 297 x 210 mm.
- Register, "Print card sheets": 2 pages of 210 x 297 mm. The front is in the left slot at 16.4 / 31.54 mm; the back is in the mirrored right slot at 108 mm. Each card is 85.6 x 53.98 mm with 8 cut marks. The card shows the real class "Form 1 A" and no birth date.
- Defects found and fixed during these checks:
  - The preview card was hidden when a template had no wording of its own.
  - The Print button was hidden for designed certificates with an empty body. Fixed at the source: the design's wording is now frozen into `rendered_body`.
  - The title field kept the first design's name.
- The system print dialog itself was not opened: the pane cannot show it, so `window.print` was intercepted.

## Not covered
- Physical printing and phone QR scanning (B-02).
- An end-to-end browser test of issuing.

## Report cards (T-RC-01), 2026-12-03
- `apps/examinations/tests/test_report_cards.py`: 21 tests, all pass. The whole examinations app: 99 passed.
- They cover: per-paper full marks; absent, not recorded and pending never counted as zero; a real zero counted; unpublished exams refused; annual equal weighting and one exam per term; draft marking; pagination with a repeated table header; long and hostile text wrapped and escaped; all four layout samples; publishing freezes values and pages; idempotent prepare; corrections supersede only on publication; class preparation; the API flow; teachers limited to their own class without publish rights; no access without a grant.
- Browser check, dev database (Form 1 A, "Mid-Term Test - Term 1"): prepared 8 drafts; opened a draft (one A4 page, 794 x 1123); saved a test teacher comment and saw it in the redrawn page; Print built an A4-portrait region with the draft footer. `window.print` was intercepted. Nothing was published.
- Full backend suite after report cards: the same 6 known failures (5 `core/test_backup`, 1 `helpdesk::test_log_a_complaint`), nothing new. The passed count was not captured.

## Template editor (T-ED-01), 2026-12-03
- `apps/certificates/tests/test_layouts.py`: 46 tests pass; the certificates app 167 (121 existing + 46).
- They cover: rejection of unknown types, properties, fields, unsafe colours, off-page and out-of-range values, QR size and count, duplicate ids, element limit; clean starters for all 12 pack designs and the frame/plain pages (sample and long multilingual names); millimetre output; long names shrinking and wrapping without loss; over-long words broken; overflow reported; Unicode kept and markup escaped; safe-area problems; overlap warnings; logo re-encoding and low-resolution warning; SAMPLE marking and a real QR only when issued; numbered immutable versions, restore and duplicate; templates pinned to a version; issuing from a layout (QR decodes, hash, page size recorded); issuing refused when a real name cannot fit; unusable or archived versions refused; layouts in use cannot be deleted; the API flow and the permission check.
- Full backend suite with the editor: the same 6 known failures, nothing new.
- Browser check (dev database, test layout "TEST editor check" from the Sports design): created and opened; dragged with snapping; arrow nudges; undo and redo back to the saved state; overlap warning; overflow problem with the long-name test (red frame, "Checks (1)"); saved version 2 with a note; version list and reopening version 1; add, duplicate and delete; gallery thumbnail; Designs page layout choice; 375 px width without sideways scroll; leaving through an in-app link with unsaved changes asks first.
- Frontend: `tsc --noEmit` and eslint clean on the changed files.
