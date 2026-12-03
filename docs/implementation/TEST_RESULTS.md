# Test results

## 2026-11-20: production-readiness regression in progress

- Frontend tests passed 9 cases; full lint, TypeScript checking and the
  production build also passed. `makemigrations --check --dry-run` reported no
  changes against the isolated configuration.
- A synthetic production-settings deployment check initially reported 21 API
  schema issues. Distinct schema names for attendance and examination marks
  removed a request-component collision; its regression test passed. The check
  initially reported 20 remaining issues. Explicit computed-field response
  types, distinct Paynow operation IDs, callback/review schemas, query-free
  learner introspection and stable enum names reduced the check to **zero
  issues**. Four schema tests passed. This is not a check of the school's
  deployed environment.
- The isolated full backend regression passed **2,792 tests in 1,683.33
  seconds**, without skips. It began before the changes made during this pass;
  the changed areas were tested separately as described below.
- Three focused synthetic tests passed for access-checked download links and
  missing or unavailable files. Download metadata now points to the
  permission-checked fetch action; inaccessible files do not increment download
  counts. The full Download Center suite passed **77 tests**. This
  does not prevent a web server from directly serving the existing general
  media directory.
- Synthetic Paynow callback, review and guardian-checkout tests passed with
  mocked provider interactions. Admission application tests passed after the
  consent-choice refactor. These do not verify a provider sandbox or school
  workflows in a browser.
- Browser acceptance remains blocked after automatic approval review rejected
  the backend and frontend launch with "blocked by policy". The synthetic
  tests do not constitute a production sign-off.

## 2026-11-19: admission draft form

- The form can save a draft without emergency contacts or consent records; it
  refuses to silently discard partly entered details and never creates consent
  without an explicit acknowledgement. The backend still checks required
  information before submission.
- Frontend unit tests passed **9 tests**, including three draft-specific cases;
  focused lint, TypeScript and the production build passed. Browser acceptance
  remains outstanding.

## 2026-11-19: isolated local preview

- Created a separate local preview PostgreSQL database and Redis instance,
  applied migrations there, and seeded foundation roles and a preview-only
  administrator. No school records were copied or modified.
- The local preview profile forces separate database, cache and file roots,
  disables Paynow and external AI, and uses in-memory email. Four configuration
  tests and Django's database system check passed; an in-process CSRF, login and
  authenticated-session check returned HTTP 200 for each.
- Automatic approval review rejected starting the backend and frontend with
  "blocked by policy". The database and Redis are running, but the application
  servers are not listening; this is not browser acceptance.

## 2026-11-19: receipt ORM update safeguards

- Added guards against ordinary queryset and model-instance updates to receipt
  financial fields and deletion state, while retaining note edits and the
  dependency-checked deletion service. Synthetic billing, currency and legacy
  tests passed **361 tests in 175.32 seconds**. After additional stale-write
  and note tests were added, focused receipt and exception-review tests passed
  **29 tests in 76.80 seconds**. Raw SQL and deliberate low-level bypasses
  remain outside application-level protection.
- An isolated full regression then reported **2,788 passed and 2 failed**:
  deletion of unrelated users triggered a guarded empty receipt update in
  Django's deletion collector. The guard was corrected to allow a no-op when
  no receipts match, without allowing a matching receipt to be changed. Both
  failed tests and the receipt integrity suite then passed **26 tests**. The
  subsequent isolated full regression passed **2,791 tests in 790.38 seconds**
  without skips.
- Added an account-admin safeguard for users referenced as receipt creator,
  receiver or deleter, including soft-deleted receipts. A separate synthetic
  admin test passed for the notice, individual delete refusal, bulk-action
  removal and retention of receipt history. The test was added after the full
  regression began and is therefore not included in that run. Concurrent account
  deletion versus receipt creation and browser acceptance remain open.

## 2026-11-19: allocation history and revision-based corrections

- Added service-recorded allocation creation, change and reversal events,
  including before/after amounts, actor snapshots and correction reasons.
  Staff corrections and reversals require the observed allocation revision and
  a reason. The service writes events atomically with the allocation. The UI
  provides receipt allocation controls and a read-only history page.
- The affected API, history, concurrency and rollback tests passed **65 tests
  in 88.83 seconds**. Frontend focused lint and the production build passed
  after the final copy edit. A subsequent complete isolated regression passed
  **2,784 tests with no skips in 685.25 seconds**; the disposable PostgreSQL
  and Mailpit services were stopped afterward.
  Migrations `billing.0010`–`0012` have only been used in test databases.
- No missing historical events are invented. Direct ORM or SQL writes can
  bypass event logging. This is not a refund, ledger reversal, maker-checker
  approval or a complete audited receipt correction workflow; school policy,
  accountant review, browser and physical-print acceptance remain open.

## 2026-11-19: allocation reversal race

- The reversal service now rechecks the receipt, invoice and allocation under
  locks and reports a conflict if they are unavailable. The API maps that
  conflict to HTTP 409. An initial focused run passed **57 tests in 77.13
  seconds**. A later change also rejects a changed amount or timestamp in stale
  allocation edits and reversals; the billing suite passed **231 tests in
  111.74 seconds** afterward.
- The prior full regression predates this change. Reversal audit history,
  approval policy and financial correction workflows remain open.

## 2026-11-19: read-only receipt exception review

- Added a paginated, searchable receipt exception API and staff page, requiring
  billing-report and journal-view permissions. It flags selected deleted receipt
  dependencies, allocation learner mismatches, cancelled or deleted invoices,
  and receipt overallocations. It does not alter records or establish that
  accounts are reconciled. The page can print its currently displayed page.
- The billing suite passed **227 tests in 141.38 seconds** against a disposable
  synthetic PostgreSQL instance, including read-only behavior, permissions,
  pagination and historical inconsistency cases. Frontend lint, TypeScript and
  production build passed after the print-button addition.
  A subsequent full isolated regression passed **2,773 tests with no skips in
  667.85 seconds**; the disposable PostgreSQL and Mailpit services were stopped.
  Browser, physical print and accountant acceptance remain open; no real school
  data was inspected or changed.

## 2026-11-18: receipt model deletion safeguard

- Direct receipt instance deletion now delegates to the locked dependency
  checks; bulk queryset deletion and hard deletion are disabled. Unlinked
  receipts can still be soft-deleted individually. Synthetic tests cover
  allocations, online links, ledger references and both managers. Direct SQL,
  raw queryset updates and other financial correction paths need separate audit.
- Billing and currency suites passed **304 tests in 173.50 seconds** against a
  disposable synthetic PostgreSQL instance before a further base-manager bypass
  was found. A full run was interrupted at 5% after that finding; no failure was
  reported before interruption. The base manager now uses the protected
  queryset; migration `billing.0009` records the manager change. Billing and
  currency suites then passed **304 tests in 151.74 seconds**. A subsequent
  safeguard rejects a receipt object from another database; focused receipt
  tests passed **18 tests in 79.84 seconds** afterward. A subsequent full
  isolated regression passed **2,767 tests with no skips in 849.87 seconds**,
  using synthetic PostgreSQL and local Mailpit. Both disposable services were
  stopped afterward. Raw SQL and direct updates remain outside this protection.

## 2026-11-18: admission application and consent revisions

- Added `learners.0008` and a monotonically increasing application revision.
  Draft edits require `expected_revision`; decisions and consent edits advance
  the application revision. Added `learners.0009` and a separate consent
  revision; individual actions compare both consent ID and revision, guarding
  against timestamp collisions and delete/recreate races. Direct database
  updates can bypass these controls.
- The learner suite passed **129 tests in 122.83 seconds**, including frozen
  timestamps and consent delete/recreate. Frontend focused lint, TypeScript and
  production build, Django system check and migration dry-run passed. The
  subsequent full regression returned **2,752 passed, 1 failed and 9 skipped
  in 800.14 seconds**. The failing payroll concurrency test could not connect
  because PostgreSQL closed the connection unexpectedly. The database
  container reported no restart or OOM kill. An isolated payroll rerun and
  investigation are in progress. A serial rerun on the same development database
  produced **4 setup errors** when the connection again closed; Django also
  warned that it could not connect to the maintenance database. A count-only
  search of recent container logs
  found no restart, OOM, connection-termination or too-many-clients message.
  The database container reports healthy internally and port 5433 is reachable,
  but the root cause remains unconfirmed. All four payroll concurrency tests
  then passed in **113.20 seconds** on a separate disposable PostgreSQL 18
  instance. A later read-only `SELECT 1` against the normal development
  database succeeded; the earlier disconnection remains unexplained. A full
  run on the disposable instance, with synthetic Mailpit and matching
  PostgreSQL client tools, subsequently passed **2,762 tests with no skips in
  765.54 seconds**. The failed standard-environment run remains part of the
  record and its disconnection remains unexplained. Both
  migrations were applied only in an isolated test database.

## 2026-11-18: latest full regression after admission version change

- Serial `python -m pytest --tb=short -r s` from `backend`: **2,751 passed,
  9 skipped in 634.22 seconds**. One skip requires an explicitly configured
  local Mailpit; eight require PostgreSQL client tools on PATH. Separate
  preceding synthetic follow-up runs passed the SMTP test and the 42-test
  backup suite with matching PostgreSQL 18 client and server tools. Those
  separate results do not change the skip count of this full run.
- The latest frontend build, targeted lint and TypeScript passed. No browser,
  provider-sandbox, production deployment or real-school recovery acceptance
  is implied by these automated results.

## 2026-11-18: examination marks allocation

- Marks sheets, marks entry and individual-result API queries now require a
  matching active subject allocation in the paper's year and class, except for
  users with exam-approval authority. Marks service calls with an authenticated
  user also require the marks change permission. Calls without a user remain an
  internal trusted path and need separate audit.
- The examination suite passed **72 tests** after the initial change, then
  **74 tests in 77.19 seconds** after adding tests for wrong year, wrong class
  and a service caller without marks permission. A subsequent anonymous-user
  guard in the result queryset has not yet been separately tested.
- A later change scopes aggregate class results and report cards to a class
  teacher in the exam year or a user with exam-approval authority. The
  examination suite then passed **76 tests in 69.90 seconds**, including the
  aggregate routes and anonymous-result access. After that run an inactive-user
  service guard and test were added. A fresh full regression was manually
  interrupted at 75% after review found a report-card academic-year mismatch;
  no failure was reported before interruption. The endpoint and service now
  reject different enrolment and exam years; the examination and personal
  portal suites passed **97 tests in 93.40 seconds**, including the year and
  inactive-user boundaries. Another full run was interrupted at approximately
  10% after identifying an unscoped learner-level analytics route; no failures
  had been reported. Learner-level analytics now require class-teacher assignment
  for the current year, or exam-approval authority for school-wide access; the
  combined analytics, examinations and personal-portal suites passed **167
  tests in 102.45 seconds**. A fresh serial full regression subsequently passed
  **2,751 tests, with 9 skipped, in 559.43 seconds**. Eight backup tests skipped
  because matching PostgreSQL client tools were not on PATH; one synthetic SMTP
  test skipped because Mailpit was not configured. The SMTP test then passed
  in **75.21 seconds** against a disposable loopback-only Mailpit container;
  the container was stopped. The complete backup suite subsequently passed
  **42 tests in 165.75 seconds** against a separate synthetic PostgreSQL 18
  container and matching client tools, including dump and scratch-restore
  checks. That container was stopped. These separate runs do not remove the
  skips from the full regression and do not prove real-school recovery. The
  subsequent change requiring a version for all draft edits postdates this full
  run; the learner suite passed **127 tests in 105.86 seconds** after that
  change, and a fresh full regression is running. This
  does not establish school policy or browser behavior. Review other reporting
  routes and school role grants and allocations before deployment. The earlier
  full regression predates these examination changes.
- After the exam page was updated to explain assignment denials and hide the
  CSV link until class results load, focused frontend ESLint, TypeScript and a
  production build passed. Browser acceptance remains outstanding.

## 2026-11-18: admission contact and consent concurrency requirement

- The server now requires `expected_updated_at` when replacing contacts or
  consent records, and `expected_recorded_at` (including explicit null for a
  new decision) for individual consent actions. At this checkpoint ordinary
  draft-field edits still accepted omitted versions; a later change now requires
  a version for all draft edits, and the learner regression passed 127 tests.
- The first focused run found an existing test using an unversioned contact
  update: **46 passed, 1 failed**. After updating that client request to send
  the version, the complete learner suite passed **127 tests in 107.74s**.
  New coverage checks missing versions, stale bulk updates and preservation of
  the intervening consent. Timestamps are not monotonic revisions, and browser
  acceptance remains outstanding.
- Django system check and migration dry-run passed; frontend unit tests passed
  **6 tests**, and frontend lint, TypeScript and production build passed.
  No school data, provider requests or deployment were involved.
- A subsequent serial full backend run completed with **2,743 passed and 9
  skipped in 904.28 seconds**. This is evidence for the code at this checkpoint,
  not for subsequent changes, and does not establish browser or production
  acceptance. Command: `python -m pytest --tb=short` from `backend`.

## 2026-11-18: disabled guardian EcoCash checkout

- User explicitly authorized a disabled-by-default guardian checkout for linked
  learners, with mocked provider tests and no live payments. No merchant account
  was configured and no provider request was made. The checkout uses durable
  request IDs, rejects a conflicting or unresolved request, and treats a timeout
  as an uncertain attempt; receipts remain unallocated until staff act.
- Focused checkout/callback/reconciliation run: **38 passed in 46.51 seconds**
  before subsequent edge cases. Frontend unit tests passed six tests and the
  focused lint, TypeScript and production build checks passed. Django system
  checks, migration dry-run and tracked Git whitespace checks passed.
- Two overlapping full billing test processes accidentally shared the same
  synthetic test database. One run reported **204 passed, 4 errors** and the
  other **109 passed, 28 failed, 70 errors**; logs show duplicate synthetic
  records and missing seeded roles, consistent with their concurrent database
  flushes. Both stopped. The serial full-suite rerun passed **205 tests in
  125.28 seconds**. A later focused checkout/review/callback/knowledge run
  passed **48 tests in 14.77 seconds**, including two-guardian concurrency,
  exact amounts, CSRF and a mocked callback-to-statement journey. A subsequent
  focused run passed **52 tests in 15.39 seconds** after adding invalid-config
  checks and explicit guards against unmocked provider calls. No actual
  school records were involved. These failures are not erased by a later pass.
- Provider sandbox interoperability, production deployment, financial acceptance,
  browser interaction, audited reversals and school policy remain unverified.


## 2026-11-18: admission consent and stale-edit protection

- A new single-decision consent action preserves other decisions and their
  historical records. Synthetic tests cover simultaneous updates to different
  decisions, a stale update to the same decision, linked-guardian validation,
  permission denial, submitted-application refusal and rollback on storage
  failure. The complete learner suite passed **126 tests in 34.34 seconds**.
- Draft and emergency-contact editors send the version opened and reject stale
  saves. The consent editor sends the previous decision timestamp. These checks
  are optional for compatibility with older API clients; such clients can still
  overwrite data. Timestamp-based checks are not a substitute for a monotonic
  revision across all possible clock and direct database changes.
- Focused frontend ESLint, TypeScript and production build passed. No browser
  interaction or school acceptance was performed. The full learner run predates
  a subsequent OpenAPI annotation-only change.


## 2026-11-18: admission response transaction integrity

- The focused admission-application and learner API run passed **62 tests in
  13.99 seconds**. Synthetic response-time storage failures during creation,
  editing, submission, approval, rejection and return-for-correction rolled
  back the corresponding database changes and enrolment.
- The complete learner test suite subsequently passed **117 tests in 15.85
  seconds**. A lost connection at commit can still leave an uncertain outcome;
  callers must check the application state before retrying. Browser and school
  acceptance remain outstanding.


## 2026-11-18: admission application pagination and verification

- Admission application and learner API suites passed **56 tests in 18.13
  seconds**. Synthetic tests cover pagination and learner filtering across
  27 applications, refusing verification of a missing private file, and a
  storage error leaving verification unchanged without revealing its path.
  A subsequent complete learner suite passed **117 tests in 15.07 seconds**.
- Focused frontend ESLint and TypeScript checks and the production build passed.
  Browser interaction remains unverified. The later readable application-history
  presentation passed focused ESLint, TypeScript and a fresh build; no
  browser or visual acceptance was performed. File existence at verification does
  not prove document authenticity, prevent later removal or replace scanning.


## 2026-11-18: admission private-upload failure handling

- Admission application and learner API suites passed **52 tests in 13.55
  seconds** after the private-upload change. Tests use synthetic records and
  files and cover successful upload, failed database save with cleanup, and
  keeping the file when the database commit outcome is uncertain.
- A later run passed **53 tests in 14.22 seconds**, including 27 synthetic
  admission documents across two pages. Frontend ESLint, TypeScript and
  production build passed; an accessibility-label-only edit was linted
  afterward. Browser interaction remains unverified.
- A process crash, cleanup failure, or a storage implementation failing while
  writing can still leave a private file for investigation. No real admission
  documents were accessed, changed or migrated.


## 2026-11-18: personal-portal knowledge guidance

- The knowledge-assistant suite passed **10 tests in 5.37 seconds**, including
  synthetic learner and guardian guidance and checks that staff billing links
  are not exposed. This verifies built-in guide mode and mocked provider paths;
  it does not establish live AI behavior or general prompt-injection resistance.
  A subsequent run with the real-login synthetic exam journey passed **14 tests
  in 5.13 seconds**. Django checks, migration dry-run and Git whitespace check
  also passed; no new schema migration was required.


## 2026-11-18: billing validation and safeguards

- The first focused billing run after the mocked provider journey reported
  **31 passed, 1 failed, 1 xfailed**: the new test incorrectly assumed the
  seeded cashier could allocate. The corrected synthetic journey uses an
  administrator for allocation, checks cashier denial, then checks the receipt
  and linked guardian statement; the subsequent focused run passed **40 tests**.
- After allocation-route fixes, the focused suite passed **42 tests**. The first
  whole-billing run then reported **178 passed, 2 errors**: transactional tests
  had cleared the synthetic numbering sequences before two fixtures ran. Their
  test setup was changed to seed before creating invoices; the rerun passed
  **181 tests in 101.78 seconds**. A later full billing run passed **183 tests
  in 110.70 seconds** after the receipt-edit protections. A later targeted run
  passed **43 tests**, and two additional race/balance cases passed separately.
  No real provider, account or school record was used.
- A later focused billing run passed **46 tests with 1 expected failure**
  in 22.52 seconds. It includes rolling back a synthetic receipt and
  queued notification when automatic allocation fails. The expected failure
  records that direct Django admin receipt creation remains available
  pending the user’s access-control decision. A fresh complete billing run
  passed **186 tests with 1 expected failure in 81.46 seconds**. After
  broadening receipt deletion checks to any matching journal reference,
  five focused ledger/admin tests passed; the full run predates that tweak.
  The user then authorized disabling Django admin receipt creation. A focused
  billing suite passed **48 tests in 23.88 seconds**, and an additional HTTP
  test passed for admin denial and successful normal billing API creation.
  The subsequent complete billing suite passed **188 tests in 97.73
  seconds**, with no expected failures. The examination suite passed
  **71 tests in 9.53 seconds** after its publication schema update.
- At the user's explicit direction, API receipt deletion now refuses allocations,
  online links and journal references. Django admin individual deletion uses the
  same service and its bulk deletion action is disabled. This is not a complete
  reversal workflow and raw ORM or other administrative mutation paths still need
  review. The user subsequently authorized protecting receipt financial fields;
  ordinary API and admin edits now permit note changes only. Direct Django
  admin receipt creation is disabled as authorized; raw ORM paths still require review.

## 2026-11-18: report-card journey and receipt deletion finding

- Synthetic examination and personal portal regression: **90 passed in
  22.44 seconds**. It covers teacher-entered marks, publication approval,
  linked learner and guardian report cards, unrelated and anonymous denial,
  unpublishing, strict publication input, and preservation of a newer
  publication state during an ordinary edit. The user explicitly authorized
  closing the exam approval bypass. Browser and paper acceptance remain open.
- An isolated synthetic test of deleting an allocated receipt reproduced the
  concern: the API returned **204** where the proposed safeguard expected 409.
  The explicit `--runxfail` diagnostic therefore failed (1 failed); its normal
  run was marked **1 xfailed** while the financial-policy decision was pending.
  The user selected the safeguard, and the regression now passes. No real
  receipt or school data was changed; school accounting acceptance remains.

## 2026-11-18: learner homework portal and admission form

- The focused admission-application, personal-portal and homework API suite
  passed **58 tests in 29.87 seconds**. Synthetic tests include a learner
  retrieving their own current and historical submission, and refusal to
  expose submission contents or the private file to an unrelated learner or
  linked guardian. This run predates the later admission approval error fix.
- Frontend ESLint and TypeScript checks passed for the changed portal and
  admission components. The build log shows successful compilation and static
  page generation; its previous process exit status could not be recovered.
  A browser acceptance test and direct interaction with the reset form remain
  outstanding.
- After correcting approval integrity-error handling, the combined suite passed
  **59 tests in 24.57 seconds**. A later admission-only suite passed **25 tests
  in 15.93 seconds**, including an actual PostgreSQL learner/year uniqueness
  violation and an unrelated integrity failure. Changes to the consent form
  still require direct browser acceptance.
- After adding human-readable admission year, term and class names, the
  admission/portal/homework suite passed **60 tests in 31.91 seconds**.
  Focused ESLint, TypeScript and a fresh production frontend build passed.
  Django system checks, migration checks and the normal Git whitespace check
  also passed; no new schema migration was required.

## 2026-11-17: uncertain online-payment review

- Paynow review, initiation, recovery, callback and reconciliation tests:
  **43 passed in 51.67 seconds**, using synthetic provider responses and an
  isolated test database. The new test checks that unknown and stale sending
  attempts appear to finance staff, fresh or unstarted attempts do not, and
  teachers and anonymous users are denied. Listing does not send or settle.
- Focused frontend ESLint and TypeScript checks and `npm run build` passed.
  No browser or provider sandbox acceptance is implied.
- Django `manage.py check` and `makemigrations --check --dry-run` passed;
  `git diff --check` passed under the workspace Git configuration.
- Guardian checkout, reconciliation actions, approved sandbox testing, live
  activation and financial acceptance remain outstanding.

## 2026-11-17: homework submission race and failure handling

- Focused personal portal, homework API and private-storage tests initially
  reported **32 passed, 2 failed** because two new tests expected exceptions to
  escape the project's API exception handler; it correctly returned HTTP 500.
  After correcting those expectations, the expanded suite passed **37 tests in
  13.22 seconds**.
- Two concurrent synthetic uploads resulted in one submission and one conflict,
  with exactly one stored file. Additional tests cover rollback and cleanup,
  unrelated database errors, cleanup failure without logging a private filename,
  and retaining the file when commit outcome is uncertain.
- A process crash, failure while storage itself is writing, cleanup failure, or
  an uncertain commit may still leave a private file for operator investigation.
  These tests do not prove browser acceptance or all storage implementations.
- The earlier 2,648-test full regression predates this change.

## 2026-11-17: backend and frontend regression

- An initial invocation accidentally used the system Python and stopped before
  test collection because `pytest-django` was unavailable. A second invocation
  was stopped when the PostgreSQL client directory was found to be incorrect.
  The regression was restarted with the project virtual environment and the
  matching workspace PostgreSQL 16 clients. Result: **2,648 passed, 1 skipped
  in 667.56 seconds**. The opt-in local SMTP test was the skipped test; it was
  run separately below. The run started before the backup diagnostics change.
- A separate targeted pytest invocation was started while the full run was
  active without `--reuse-db`; it emitted setup errors and was interrupted
  before a complete diagnosis. The targeted tests must be rerun after the
  full suite, without concurrent use of the test database.
- After the full suite, the opt-in SMTP journey and six parametrized backup
  diagnostic cases ran against a disposable, loopback-bound Mailpit and the
  isolated test database: **7 passed, 36 deselected in 6.67 seconds**.
  The diagnostic tests check known classifications and ensure synthetic
  sensitive strings are absent from surfaced errors. The container was
  stopped after the run. The earlier database connection failure remains
  unexplained.
- Frontend `npm test` passed all four tests, and `npx tsc --noEmit` and
  `npm run lint` both passed on the current working tree. These checks do not
  include browser or print acceptance.
- `git diff --check` passed under the workspace Git configuration. An
  experimental invocation forcing `core.autocrlf=false` flagged CRLF line
  endings as trailing whitespace across existing files; the override was
  not retained and no line endings were changed.

## 2026-11-17: local SMTP password reset

- Started a disposable, loopback-bound Mailpit container with synthetic test
  accounts and `example.invalid` addresses; no real email or school data was
  used. `apps/accounts/tests/test_reset_smtp_integration.py` is opt-in through
  explicit local test-port variables and otherwise skips.
- The first run reported **1 failed, 18 passed** because the test parser did
  not handle message line endings. After correcting the parser, the same test
  set passed: **19 passed in 8.93 seconds**. It covered request, SMTP receipt,
  token confirmation, replay refusal and sign-in with the new password.
- The current product emails a token to paste, not a reset link. The browser
  journey and actual production email deliverability remain unverified.
- A subsequent `apps/accounts/tests/test_auth.py` run passed **19 tests in
  8.74 seconds**, including the newly added expired-token rejection test.
- After adjusting the generic response to avoid promising delivery, the same
  auth suite passed again: **19 passed in 8.97 seconds**.
- Mailpit's [integration-testing documentation](https://mailpit.axllent.org/docs/integration/)
  describes the local text-view endpoint used by the test. A test-only Mailpit
  startup step was added to CI, but that hosted workflow has not run.

## 2026-11-17: admission document policy

- Command: `python -m pytest --reuse-db -q -o addopts='' apps/learners/tests --tb=short`
- Result: **100 passed in 14.73 seconds**, using an isolated test database and
  files. Coverage includes conditional document rules, required verification,
  missing files, malformed policy, no partial creation on policy error, and
  hiding document-specific status from a user lacking document permission.
- A frontend TypeScript and focused lint check passed for the initial policy
  status display, and `npm run build` passed after that display was added.
  A later focused admission-application run passed **21 tests in 23.28 seconds**;
  after adding the storage-error case it passed **22 tests in 15.46 seconds**.
  School policy configuration, browser acceptance, malware
  scanning and retention are not verified. The policy defaults to no rules.

## 2026-11-17: database backup snapshot

- PostgreSQL 16, isolated test database, matching client tools. A synthetic
  concurrency test added a learner and payment after snapshot export, then
  created and restored the dump. Manifest counts and payment total matched the
  snapshot and restore; the later committed records stayed outside it.
- Full focused backup/media/deployment/homework-storage suite: **49 passed in
  139.99 seconds**. A subsequent strengthened learner-and-payment concurrency
  test, archive-collision test and failed-dump cleanup test passed: **3 passed
  in 30.87 seconds**. The 2,633-test backend regression predates this change.
- File archives are not atomic with the database snapshot. No production data
  or actual school restore was used.

## 2026-11-17: backend regression baseline

- Environment: Windows, Python 3.13.14, isolated PostgreSQL test database and
  matching PostgreSQL 16 client tools; no school records were used.
- Command: `python -m pytest --reuse-db -q -o addopts='' --tb=short` in
  `backend`, with the local PostgreSQL 16 client directory on PATH.
- Result: **2,633 passed in 681.21 seconds**, exit 0. This run started before
  the later personal-history error-envelope fix, so that change requires a
  separate focused run. No browser or provider sandbox acceptance is implied.

## 2026-11-17: CI configuration

- Parsed `.github/workflows/ci.yml` with PyYAML `BaseLoader` and checked the
  expected triggers, backend/frontend jobs, read-only contents permission and
  isolated test-mail-catcher step.
- Result: passed structural checks. The workflow has not been published or run
  on GitHub; action compatibility, package availability and hosted test results
  remain unverified.
- A separate disposable `postgres:16-alpine` container with a generated
  synthetic password started and answered a synthetic query. This validates a
  similar local bootstrap, not the full hosted workflow. The test container
  was stopped and removed; no school database was used.

## 2026-11-17: frontend baseline

- Commands: `npm test`, `npx tsc --noEmit` and `npm run lint` in `frontend`.
- Result: **4 tests passed**, followed by successful TypeScript and lint checks. This
  is not a browser, responsive-layout, print-preview or school acceptance test.
- After the admission-document status refresh change, `npm run build`, focused
  ESLint and TypeScript checks passed. Browser verification remains outstanding.

- Backend `python manage.py check` and `python manage.py makemigrations --check
  --dry-run` also passed; these do not prove production deployment readiness.

## 2026-11-17: knowledge assistant

- Command: `python -m pytest --reuse-db -q -o addopts='' apps/core/tests/test_knowledge.py --tb=short`
- Result: **8 passed in 8.17 seconds**. This includes a synthetic guide-mode
  request attempting to reveal another learner and an unauthorised billing
  link. External provider behavior is mocked or disabled; this does not
  establish general prompt-injection resistance or live provider behavior.

## 2026-11-17: homework and portal regression

- Command: `python -m pytest --reuse-db -q -o addopts='' apps/core/tests/test_personal_portal.py apps/core/tests/test_knowledge.py apps/homework/tests/test_api.py --tb=short`
- Result: **37 passed in 12.79 seconds**. Covers the duplicate-submission error
  envelope, a synthetic learner submission and teacher review, role scoping and
  knowledge-assistant checks. It does not establish a complete browser journey.
- After the subsequent personal-history error-envelope fix, the same focused
  suite was rerun: **38 passed in 11.10 seconds**.

## 2026-11-17: initial production Compose audit

- Environment: Windows development workspace, Docker CLI 29.9.1 and Docker
  Compose 5.6.0.
- Command: `docker compose -f infra/docker-compose.prod.yml config --no-interpolate --no-env-resolution --quiet`
- Result: passed (exit 0). This validates Compose configuration syntax; it does
  not build or run the stack, check volume ownership or migrate existing files.
- Previous automated and synthetic browser results are recorded in
  [testing progress](../TESTING_PROGRESS.md). They are historical evidence,
  not newly re-executed results for this milestone.
- Pending: isolated container persistence and cross-service access verification;
  real school backup restore and physical print acceptance require authorisation.

## 2026-11-17: synthetic media recovery

- Command: `python -m pytest -q --reuse-db apps/core/tests/test_media_restore.py apps/homework/tests/test_submission_storage.py --tb=short`
- Result: 10 passed on the first run. Synthetic archive checks covered public and
  private staging, checksum mismatch, unsafe paths and links, size limits and
  refusal to overwrite existing or configured live destinations.
- The combined PostgreSQL database and private-media test passed in an initial
  run. A later expanded run (`test_media_restore.py`, `test_backup.py`,
  `test_deployment_config.py`, `test_submission_storage.py`, matching PostgreSQL
  16 tools) finished with **47 passed, 1 failed**: `pg_dump` reported its
  server connection closed during the combined test. The development health
  check subsequently reported database and Redis healthy. Cause is not yet
  established. An isolated rerun of
  `test_database_and_private_media_recover_together` passed (1 passed in 30.71s).
  The isolated success does not establish why the expanded run failed. This is
  not production data. After the stalled image build was stopped, the same
  expanded suite passed: **48 passed in 113.78 seconds**. The earlier failure's
  cause remains unknown.
- Media staging does not start the restored application, check every object
  permission, restore into live locations or verify a real school backup.
- A later `test_media_restore.py` run passed **13 tests in 0.85 seconds**,
  including hard links, case-colliding names and the archive-member limit.

## 2026-11-17: build-context exclusion

- Built an isolated local `alpine:3.20` fixture with `--network none` and the
  backend's `.dockerignore`. The fixture contained synthetic `.env`, public
  media and private-homework files plus an ordinary file.
- Result: passed. The image contained the ordinary file and did not contain
  those three excluded paths. This covers those examples, not every possible
  location where an operator might place sensitive data.
- A second local synthetic fixture using `frontend/.dockerignore` passed: an
  ordinary file was present and `.env.local`, `node_modules` and `.next` were
  absent. This is not a build of the actual frontend image.
- A separate backend image build stalled for several minutes while retrieving
  Debian package indexes and was stopped; the real image was not built or
  deployed. The cause of the stalled download was not established.

## 2026-11-17: isolated volume mechanism

- Built a synthetic Alpine image locally with the same non-root UID and private
  home-directory ownership pattern. Two separate `docker run --rm --network
  none` containers shared a newly created synthetic named volume: the first
  wrote a synthetic file and the second read it successfully. The temporary
  synthetic volume was removed afterward. The fixture user's `HOME` was
  `/home/school`.
- This validates Docker's volume initialization and sharing for the fixture;
  it does not replace a build and runtime test of the actual backend image or
  migration of an existing deployment's files.
