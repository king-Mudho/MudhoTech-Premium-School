# Session state

Last updated: 2026-12-03. Branch `feat/school-pulse-shell-portal`. Tranche 1 is committed (4ac9c52) and pushed. Report cards (T-RC-01) are **uncommitted**.

## Where things stand
- Tranche 1 (design pack: certificates and ID cards, with verification) is implemented. The backend is tested; the frontend passes type-check and lint.
- The dev database is migrated (`certificates.0003`, `schoolsettings.0002`). Its one existing document got its own token.
- `/verify/<token>` was checked in the browser against a real dev document ("Genuine and current", initials only) and an unknown code ("No matching document").

## Exact next actions
1. Done 2026-12-03: browser checks of the picker, preview, issue and print regions. The dev database now holds two TEST templates plus CERT000002 and IDC000001 (issued to ADM00001). On 2026-12-03 the user decided to keep them as they are, so do not revoke or deactivate them.
2. Fill in the school phone, email or website in settings (B-07).
3. Set `PUBLIC_SITE_URL` for any shared or staging environment. (B-03)
4. Print one certificate and one card sheet on the school printer; scan the QR codes. (B-02)
5. Report cards (T-RC-01) are built and browser-checked on 2026-12-03. Migration `examinations.0002_reportcard` is applied to the dev database. Eight TEST drafts exist for Form 1 A from "Mid-Term Test - Term 1" (Tapiwa Moyo's has a test teacher comment). None has been published. They are drafts, so they can be deleted from the publish page.
6. Open decisions for report cards: B-08 (portal release), B-09 (annual weighting), B-10 (teacher comments).
7. Next tranche: T-CRT-13 (logo and signature images), then T-CRT-14 (template lifecycle).

## Environment notes
- Backend tests: `backend/.venv/Scripts/python.exe -m pytest` (no xdist installed). Do not run two suites at once: they share the `test_mudhotech_school` database.
- If `next dev` serves 404 for every route, stop it and delete `frontend/.next/dev` (a generated cache).
- `zxing-cpp` is needed only by the QR decoding tests (development requirements).

## Template editor (T-ED-01), 2026-12-03, uncommitted
- Backend: `apps/certificates/layouts/` (schema, renderer), `services/layout_service.py` (BR-CRT-013..016), models `CertificateLayout`/`CertificateLayoutVersion`, `CertificateTemplate.layout_version`, migration `certificates.0004_layouts` (applied to dev DB), API `/certificates/layouts/`, tests `test_layouts.py` (46 pass; certificates app 167 pass).
- Frontend: `/certificates/layouts` gallery, `/certificates/layouts/[id]` editor (`features/certificates/layout-editor/`), Designs page can pin a template to a layout version and move it to the latest. tsc and eslint clean.
- Browser-checked: create from pack design, drag, snap, nudge, undo/redo, overlap warning, overflow problem, save version with note, version history, open old version, add/duplicate/delete, gallery thumbnail, 375px width.
- Dev DB holds a test layout "TEST editor check" (2 versions, no templates). Delete or keep as the user prefers.
- Done since: rules BR-CRT-013..016, ADR-009/010, test results, in-app link guard for unsaved changes.
- Still to do: ID-card front/back editor; template lifecycle (T-CRT-14); logo/signature uploads (T-CRT-13).

## Logo and signatures (T-CRT-13), 2026-12-03, committed 66be84b and pushed
- Backend: `certificates/branding.py` (BR-CRT-017), `Signatory` model, migrations `certificates.0005_signatory` and `0006_signatory_permission` (both applied to the dev DB), `services/signatory_service.py` (BR-CRT-018/019), API `/certificates/signatories/`, signature image elements in layouts, `GET/POST/DELETE /settings/school/logo/`, `motto` on the school profile. Tests `test_branding.py` (13 pass); certificates and schoolsettings apps pass.
- Frontend: logo card and motto on Settings → School Profile; `/certificates/signatories`; "Signature…" add menu and "Signed by" field in the template editor. tsc and eslint clean.
- Browser-checked: a non-image logo is refused; a synthetic logo uploaded, shown (600×600) and then removed, so the school has no logo again; a signatory added from a synthetic JPEG (trimmed 800×260 → 674×166); the signature added to "TEST editor check" in the editor and drawn, then undone without saving.
- Dev DB now holds a signatory "TEST Signatory" (used by no layout, so it can be deleted from the Signatories page).
- Next: T-CRT-14 (template lifecycle) or the ID-card front/back editor.

## Design review (T-CRT-14), 2026-12-03, committed 331182d and pushed
- Backend: `TemplateStatus`, `status` on both design models, `TemplateEvent`, migrations `certificates.0007_template_lifecycle` and `0008_template_lifecycle_data` (both applied to the dev DB: every existing design is now approved with an "Approved when review began" entry; admin holds `approve` on both design modules). `services/template_lifecycle.py` (BR-CRT-020..023). Endpoints `submit`, `withdraw`, `approve`, `return`, `retire`, `reinstate`, `history` on `/certificates/designs/<id>/` and `/certificates/id-card-designs/<id>/`; `?status=` filter. Tests `test_lifecycle.py` (17 pass).
- Frontend: Review column with status badge, step menu, note dialog and history on the Designs page (both tables); the Issue page offers only approved, active designs. tsc and eslint clean.
- Browser-checked: added "TEST review check" (draft), submitted it, my own approval refused ("someone else must approve it"), withdrew it, history shows all three steps; the Issue page does not offer it.
- Dev DB holds the draft design "TEST review check" (nothing issued; it can be deleted).
- Open decision B-11: single-administrator schools cannot self-approve.
- Next: the ID-card front/back editor, or T-CRT-12 once a PDF engine is chosen (B-01).

## ID-card front/back editor (T-ED-01, cards), 2026-12-03, committed 510bcbf and pushed
- Backend: card pages `card-landscape` and `card-portrait` (CR80) with a 3 mm safe margin and 12 mm minimum code (B-12); `CARD_FIELDS` with no private details; layout `kind`; `back_background` and `back_elements` on versions; `IdCardTemplate.layout_version`; migration `certificates.0009_id_card_layouts` (applied to the dev DB). Card starts `card-design:<key>`, `card-frame-*`, `card-blank-*`. Issuing draws both sides with the photo and a real code (BR-CRT-024..026). Tests `test_card_layouts.py` (32 pass); certificates and schoolsettings apps pass.
- Frontend: the gallery has Certificates / ID cards, card starting points and front-and-back thumbnails; the editor has a Front/Back switch, card-sized new elements, a Photo element, card fields, per-side backgrounds and side-labelled checks (clicking one opens its side); the Designs page lets an ID-card design use a card layout and move to its latest version; the print sheet lays portrait cards 3 × 3. tsc and eslint clean.
- Browser-checked: created "TEST card editor check" from the navy-and-gold pack card, both sides drawn; added text on the back (card-sized), overlap warning, a safe-margin problem labelled "Back" and shown on the Back switch, clicking it from the front switched sides, undo, saved version 2 (10 front, 8 back elements); added the draft ID-card design "TEST card layout design" pinned to it (no field list); gallery thumbnail shows both sides.
- Not checked in the browser: issuing and printing a layout card, because B-11 stops the only administrator approving the TEST design. The issuing path is covered by tests (photo, decoded QR, no private details); the portrait print sheet is type-checked only.
- Dev DB holds the layout "TEST card editor check" and the draft design "TEST card layout design" (nothing issued; both can be deleted, the design first).
- Open decision B-12: confirm the card margin and code size on the school's printer.

## Follow-up fixes after the ID-card editor, 2026-12-03, committed c71926c and pushed
- Fixed: copying an ID-card layout made a certificate-kind layout on a card page (`duplicate_layout` now keeps `kind`).
- Added: an ID-card preview on the Issue page (front and back, any card kind) through `POST /certificates/issued/preview-card/`; nothing is issued or numbered. Previews of certificates and cards now list warnings as sentences (`notes`), so the missing-photo warning of BR-CRT-026 reaches the issuer.
- Changed: a cardholder without a photo is warned about in previews too; the editor's sample (no cardholder) is not.
- Added: the print-sheet geometry moved to `features/certificates/card-sheet-layout.mjs` with node tests (8), covering portrait cards 3 × 3, gaps, margins, mirrored backs and mixed batches.
- Browser-checked: the TEST pack card previewed for a learner with no photo (both sides and the warning); the draft layout card previewed through the API with the warning and no document issued; a card layout copied (kind kept) and the copy deleted; the Register card sheet still prints the front at 16.4 / 31.54 mm and the back at 108 mm.
- Left as is: "not found" errors from the certificates API return 409, which an existing test (`test_parity`) asserts.

## Issuer notes and whole-class issuing, 2026-12-03, committed and pushed
- Added (BR-CRT-027): a text whose field is empty (school contact, motto, a learner's class) now gives a plain warning in the editor, the preview and on issuing, saying what prints and where to fix it. This makes B-07 visible instead of silent.
- Added: issuing one document returns `notes`; a batch returns `warnings` (per learner, with serial) and `documents` (ids). The Issue page shows the notes after issuing.
- Added: the Issue page can issue a learner design to a whole class (confirmation first), lists what was skipped and what is worth a look, and prints the new ID cards on A4 sheets.
- Tests: 4 more in `test_card_layouts.py` (41 pass); certificates app passes with no existing assertion changed.
- Browser-checked: the whole-class switch, Form 1 A counted as 8 learners, the confirmation text, and that cancelling issues nothing (4 documents before and after). Not checked in the browser: the result panel and printing after a real batch, because that would issue 8 documents to real dev learners; it is covered by backend tests and type-checked.

## Maintenance: the 6 known test failures, 2026-12-03, not yet committed
- Fixed T-DEF-05: `helpdesk/tests/test_api.py` gives the complaint a due date a week after today, so the test no longer depends on the calendar.
- Fixed T-DEF-04: the backup tests took `POSTGRES_CLIENT_BIN` from the local `.env`, which points at a folder that no longer exists, so the code correctly refused with `tool_missing`. An autouse fixture in `core/tests/test_backup.py` now sets it to empty; the tests about that setting still set it themselves. The backup code is unchanged and no assertion changed.
- For the developer: `backend/.env` still has `POSTGRES_CLIENT_BIN=C:/xampp/htdocs/MudhoTech-Premium-School/backend/.local/postgresql16`. The client tools are now in `backend/.local/postgresql16`, so real backups from this checkout will fail until that line is updated. `.env` was not edited.
- Full backend suite: 2973 passed, 9 skipped, 0 failed.

## Billing audit, 2026-12-03, not yet committed
- Audited billing invoicing and payments (see `SYSTEM_AUDIT.md`). Fixed:
  - D-010: cancelling an invoice now reverses its ledger entries.
  - D-011: cancelling now locks the invoice (billing and partners).
  - D-012: a discount can no longer take an invoice below what has been paid.
- Rules BR-BIL-022 and BR-BIL-023. 6 new tests; full backend suite 2979 passed, 9 skipped, 0 failed.

## PayNow audit, 2026-12-04, not yet committed
- D-013 fixed (BR-BIL-024): a signed cancelled or failed status now closes the attempt ("failed"), so a declined EcoCash prompt no longer blocks the learner's online payments. A paid status arriving afterwards is held for finance review. Attempts awaiting an outcome for 30 minutes are listed in the review queue. The guardian screen says "Not paid: cancelled or declined" and allows a new payment.
- Migration `billing.0013_online_attempt_failed_status` (choice and constraint only) applied to the dev database.
- Docker Desktop was not running on 2026-12-04; it was started to bring back the dev database.
- Full backend suite: 2984 passed, 9 skipped, 0 failed. Frontend 18/18, tsc clean.

## Finance audit and Educlass theme, 2026-12-04, committed
- D-014/D-015 (BR-FIN-017): fiscal periods cannot overlap, closed periods' dates cannot change, periods cannot shrink away from their entries, and posting locks the period against a concurrent close.
- D-016 (BR-FIN-034): bank reconciliations after the first now balance; earlier-cleared lines count as cleared.
- ADR-014: on-screen theme uses the Educlass palette sampled from its public previews (no kit downloaded: no subscription); print keeps the logo blue.
- Full backend suite: 2991 passed, 9 skipped, 0 failed.

## Payroll audit, 2026-12-04, committed 751b258
- D-017 to D-020 fixed: leave across periods split (BR-PAY-011), former staff excluded (BR-PAY-012), overlapping runs refused (BR-PAY-013), run locked for approval, payment and payslip changes (BR-PAY-009).
- Full backend suite: 2997 passed, 9 skipped, 0 failed.
- Open policy point: pro-rating pay for joiners and leavers.
- Next in T-AUD-01: accounts, learners, medical.

## Accounts audit, 2026-12-04, committed 29197cd
- D-021 fixed (BR-AUTH-003): failed sign-ins are counted with an atomic database update, so parallel wrong passwords all count and the lockout holds.
- Full backend suite: 2999 passed, 9 skipped, 0 failed.
- Noted, not changed: `X-Forwarded-For` trusted for the client IP; reset confirmation validates the password without the user.
- Next in T-AUD-01: learners, medical.

## Learners audit, 2026-12-04, committed 5bb3a13 and pushed
- D-022 to D-025 fixed: promotion of merging classes no longer fails on shared roll numbers, and unknown target classes are refused (BR-LRN-016); transfer refuses a taken roll number (BR-LRN-017); deleting a learner disables their portal login (BR-LRN-018).
- `roll_numbers_cleared` added to the promotion result and its frontend type.
- Full backend suite: 3003 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: medical.

## Dashboard and analytics charts, 2026-12-04, committed 81b3acc and pushed
- Full backend suite: 3015 passed, 9 skipped, 0 failed.
- Chart components (`frontend/src/components/charts/charts.tsx`): trend line/area, bar list with drill-down, stacked columns, segmented bar, each with a hover/keyboard readout and a table view. Colour roles `--viz-*` in `globals.css` (ADR-015).
- Dashboard: "The last twelve months" row (fees invoiced and collected, attendance rate, learners by grade with girls and boys), shown only to holders of `reporting.bi` and each chart only with its module permission.
- Analytics: "Where it happens" explorer, five measures at school, grade and class level; clicking a grade opens its classes.
- Backend: `/analytics/breakdown/` and `/analytics/breakdown/measures/` (BR-BI-006..008); D-026 fixed (outstanding fees double-counted).
- Browser-checked on the dev data: all charts, hover readout, drill from Form 1 to its classes, all five measures; no new console errors.
- Dashboard panel decoration: an original SVG globe (`frontend/src/components/illustrations/globe.tsx`), drawn for the project. The Envato "Earth 3D Icon" was not used: downloading it needs a subscription, which was not bought.

## Medical audit, 2026-12-04, committed e4bfe1a and pushed
- D-027 to D-029 fixed: staff alert lists by class use this year's enrolments and drop learners who have left (BR-MED-007); editing a clinical record is logged (BR-MED-003, migration `medical.0002`, applied to the dev database).
- Full backend suite: 3018 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 24 apps.

## Examinations audit, 2026-12-07, committed 6e07f5a and pushed
- D-030 (tied class positions now shared, BR-EXM-011) and D-031 (no grade between whole-number bands, BR-EXM-012) fixed in `marks_service`.
- Full backend suite: 3021 passed, 9 skipped, 0 failed.
- Docker Desktop had stopped again (database connection timeouts); it was restarted, which also starts the yaita containers.
- Next in T-AUD-01: the remaining 23 apps.

## Attendance audit, 2026-12-07, committed fc83cc1 and pushed
- D-032 (a teacher takes only their own classes' registers, BR-ATT-008), D-033 (withdrawn learners cannot be marked) and D-034 (holidays not counted as present in the daily report) fixed.
- Migration `attendance.0002` (learner attendance supports `approve`; roles with full rights gain it) applied to the dev database; `makemigrations --check` clean.
- Frontend: the class report shows a Holiday column and leaves holidays out of its rate; the register says "Not your class" with the reason instead of offering a retry.
- Full backend suite: 3025 passed, 9 skipped, 0 failed. Frontend: tsc, eslint and `npm test` (18/18) clean.
- Next in T-AUD-01: the remaining 22 apps.

## Discipline audit, 2026-12-07, committed 8454aa6 and pushed
- D-035 to D-038 fixed: closed incidents cannot be edited and edits keep the logging rules (BR-DIS-007); no future-dated actions, resolutions or guardian notices (BR-DIS-008); "my classes" matches the class in the incident's own year (BR-DIS-005).
- B-13 raised: teachers see every incident and any learner's behaviour record; a decision is needed.
- Full backend suite: 3029 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 21 apps.

## Staff audit, 2026-12-07, committed 9d96cad and pushed
- D-039 to D-042 fixed: roles need account administration and are audited (BR-STF-007); deleting staff closes the login; "serving" changes only through set-active, which now reads its input properly, refuses self-lockout and is audited (BR-STF-006).
- Frontend: the role pickers on the staff page and in onboarding show only to account administrators.
- B-14 raised: librarians and nurses can read staff personal details and documents.
- Full backend suite: 3033 passed, 9 skipped, 0 failed. Frontend: tsc, eslint and `npm test` (18/18) clean.
- Next in T-AUD-01: the remaining 20 apps.

## Messaging audit, 2026-12-07, committed 294f549 and pushed
- D-043 to D-046 fixed: class audiences mean this year's class (BR-MSG-009); only the poster or the board's manager edits, takes down or reads the readership of a notice, and edits keep the posting rules (BR-MSG-010); a queued campaign is claimed by one worker (BR-MSG-007).
- Frontend: the notice board shows Readership and Take down only where `can_manage` is true.
- Full backend suite: 3037 passed, 9 skipped, 0 failed. Frontend: tsc, eslint and `npm test` (18/18) clean.
- Next in T-AUD-01: the remaining 19 apps.

## Homework audit, 2026-12-07, committed abce2fe and pushed
- D-047 to D-051 fixed: setting, editing, deleting, marking and reviewing homework follow one rule (allocated teacher, or `approve` on homework evaluation; BR-HW-007/008); edits keep the allocation rule and marked work keeps its class (BR-HW-006); withdrawn learners are not marked; the report rejects malformed dates.
- Migration `homework.0003` (homework evaluation supports `approve`; roles with full rights gain it) applied to the dev database; `makemigrations --check` clean.
- Full backend suite: 3042 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 18 apps.

## Academics audit, 2026-12-07, committed fa062e2 and pushed
- D-052 to D-055 fixed: an in-use class-section cannot be removed (any record pointing at it, not only allocations; 409); a refused class level edit changes nothing; editing an allocation keeps the timetable clash rules; "my classes" means this year's classes.
- Test fixture corrected: the dormitory tests' 2026 year is now flagged current, as in the medical, sport and transport fixtures; no assertion changed.
- No migration.
- Full backend suite: 3046 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 17 apps.

## School settings audit, 2026-12-07, committed d02495c and pushed
- D-056 to D-060 fixed: years, terms and currencies in use cannot be removed (409, naming what uses them); a year cannot shrink past its terms; number counters move only forward; the current term always belongs to the current year (set-current moves them together); grade bands lie within 0 to 100.
- New `schoolsettings/services/settings_service.py`. No migration.
- Full backend suite: 3052 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 16 apps.

## Inventory audit, 2026-12-08, committed 91524c3 and pushed
- D-061 to D-065 fixed: stock cannot go negative on any date, and movements cannot be future-dated; a stale return cannot return stock twice; stock goes only to current staff and open stores; stores and categories in use cannot be deleted (409); malformed report filters are a 400.
- One existing test's dates changed: `test_overdue_is_counted_from_the_due_date` issued a projector in 2020, before the fixture's stock arrived (March 2026); it now issues on 2 March 2026, with the same 12-day assertion.
- No migration. Docker Desktop had stopped (the test database was unreachable); it was started again and the database came back unchanged.
- Full backend suite: 3058 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 15 apps.

## Uniforms audit, 2026-12-08, committed c5cc58d and pushed
- D-066 to D-069 fixed: a sale is completed and voided once (locked); a sale cannot be future-dated and is checked against the stock on its date; a statement from a date carries the opening balance (page and CSV); malformed report filters are a 400.
- No migration. Frontend: tsc, eslint and `npm test` (18/18) clean.
- Full backend suite: 3063 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 14 apps.

## Fixed assets audit, 2026-12-08, not yet committed
- D-070 to D-074 fixed: impairment counts in disposal, the register, the preview and reducing balance; a run is posted once and not over days already posted or from stale figures; an asset is disposed of once and not inside posted depreciation.
- No migration.
- Full backend suite: 3070 passed, 9 skipped, 0 failed.
- Next in T-AUD-01: the remaining 13 apps.
