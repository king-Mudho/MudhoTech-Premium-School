# Module testing progress

## 2026-11-18

- The user authorized a disabled-by-default guardian EcoCash checkout. Synthetic
  tests cover linked-guardian scope, request replay, concurrent starts, timeout,
  CSRF, callback confirmation and a guardian statement; no real provider was
  contacted. A serial billing regression passed 205 tests, and a later focused
  run passed 48. Two earlier concurrent test runs interfered with the same test
  database and failed; both failures remain recorded in `implementation/TEST_RESULTS.md`.
  Browser, provider sandbox and school financial acceptance remain open. The new
  migration was applied only in the isolated test database.

- The report-card journey now exercises real synthetic logins for teacher,
  administrator, learner and guardian. The explicitly authorized approval fix
  covers ordinary exam create/edit as well as publication, and handles stale
  updates. The examination/portal suite passed 90 tests before the login
  refinement; the refined journey plus knowledge tests passed 14.
- User-authorized receipt protections block API/admin deletion with financial
  dependencies and ordinary edits to financial fields. Allocation routes now
  validate balances and learner ownership. Receipt creation and auto-allocation
  roll back together on failure. The latest full billing run passed 186 tests,
  with one expected failure before the Django admin creation decision. The
  user authorized the restriction and a subsequent full run passed 188 tests.
  No real finance records were used.

- A learner can view their own submitted homework answer and reopen their own
  attachment from the portal and history. Focused tests also check that a linked
  guardian and another learner do not receive the submission content or file.
- Admission creation captures transfer and previous academic details, clears
  acknowledgement when the selected guardian or version changes, and shows
  readable placement names. Approval reports actual learner/year constraint
  collisions without masking unrelated integrity errors. The combined synthetic
  admission/portal/homework suite passed 60 tests; frontend lint, TypeScript and
  build passed. Direct browser interaction and school acceptance remain open.

## 2026-11-17

- The finance review queue now includes unknown and stale sending payment
  attempts, warns against retrying before investigating the original
  attempt, and remains read-only. The focused synthetic Paynow suite passed
  43 tests; the frontend lint, TypeScript and build passed. Provider sandbox
  and browser acceptance remain.
- Homework submission reserves the unique row before storing an attachment;
  failure cleanup preserves files when commit outcome is uncertain. The
  focused portal/homework/storage suite passed 37 tests including concurrent
  upload, cleanup failure and uncertain-commit cases. Browser testing remains.

- Backup database dumps and their manifest counts and financial totals now use
  one exported PostgreSQL snapshot. Synthetic concurrent learner and payment
  writes were excluded consistently, and the restored database matched. Media
  remains a separate archive and a school-data restore drill is outstanding.
  See `docs/implementation/TEST_RESULTS.md` for the complete test record.
- The full backend regression passed after the initial admission workflow.
  Subsequent private-storage and individual-invoice changes passed the focused
  learner, billing API, backup and homework-storage tests with PostgreSQL 16
  client tools; the frontend production build passed. The user interface has
  not had a browser acceptance run. The existing homework storage needs a safe
  migration outside the XAMPP web root.
- Admission applications now support draft, review and decision states,
  emergency contacts, versioned guardian acknowledgements and private
  documents. Approval creates an enrolment for the existing learner; strict
  birth-date and nationality checks apply to new API admissions. The local
  migrations were applied. The learner suite and focused application and
  synthetic backup tests passed; frontend lint, TypeScript and production build
  passed. Applications have not been tested in a browser. Remaining gaps,
  including direct enrolment bypass, document policy, logistics allocations,
  fee setup and more complete UI, are in `docs/ADMISSION_REQUIREMENTS.md`.
- Admission personal details now include middle name, nationality, birthplace
  and languages. At this stage the admission screen asked for date of birth and
  nationality, while the older API still permitted incomplete records; the
  subsequent update above enforces them for new API admissions. The learner test suite
  passed (78 tests), including persistence and future-date rejection. The
  migration was applied locally; lint, TypeScript and Django checks passed.
  Browser acceptance and the remaining guide requirements are tracked in
  `docs/ADMISSION_REQUIREMENTS.md`.
- Synthetic public uploads and private homework submissions were included in a
  media archive, then read back into a fresh staging directory and compared
  byte for byte. This is not a production media restore or a general-purpose
  restore procedure. Backup names now include a unique identifier and the
  database archive is reserved exclusively to prevent overwriting another
  backup; a failed dump removes its own incomplete archive. The focused backup
  and homework-storage run passed all 36 tests after these changes. At that
  stage the database counts were collected separately; the later snapshot
  update above addresses that source of mismatch for new backups.
- PostgreSQL 16 client tools were installed in a local workspace-only directory
  and configured for the development backend. Backup tests now include real
  synthetic database dump/restore checks and detection of a modified manifest;
  the full backup test file passed. Restore drills no longer delete an existing
  scratch database, reject unsafe database names, and use separate connection
  aliases. This does not verify a backup of the school's production data.
- The complete backend regression subsequently passed with the PostgreSQL 16
  tools enabled, including the previously skipped database restore tests.
  Additional backup tests passed for an existing scratch database, invalid
  scratch names, and missing, altered or unsafe media-archive paths. Verification
  checks the media archive checksum; restoring uploaded files to the correct
  location and a school-data restore drill still require separate verification.
- The finance review queue also lists verified payments that are confirmed but
  have no receipt, including their provider reference. The focused queue tests
  passed in a separate database, and frontend lint and production build passed.
  Manual receipt retry and a complete resolution workflow remain open.
- A refund racing receipt settlement is now covered by a transactional test:
  either ordering leaves the attempt flagged for financial review and prevents
  another automatic settlement. Online Payment Review can be searched by learner,
  admission number, receipt, merchant reference or provider reference. The
  focused API tests and frontend lint/build passed. The review workflow still
  needs browser acceptance testing and a complete reversal/resolution process.

This is a working record, not a production sign-off. Browser tests below used
an isolated database and synthetic people, never the school's records.

## 2026-11-16

- A subsequent full backend regression collected 2,488 tests and completed
  successfully, with the known PostgreSQL backup-tool skips. This was before
  the later medical audit changes; those changes passed the medical test suite
  and another complete regression. The subsequent alert-scope changes were
  separately verified through the focused medical suite; a further complete
  regression also passed after them, with the same five backup-tool skips.
  A further complete backend regression passed after the Paynow initiation
  migration and its tests, again with five backup-tool skips. Six newer recovery
  tests, added during that run, passed separately. Frontend production build and
  focused lint passed; `makemigrations --check --dry-run` found no missing migration.
- Another complete backend regression passed after the review-event migration;
  the later independent-poll and review-reference changes passed their focused
  callback, transport, recovery and permission tests separately. The live local
  health endpoint returned 200, the disabled callback returned 503, and the
  review endpoint returned 403 to an unauthenticated request.
- Health-record, alert and access-log learner selectors now search the register
  rather than showing only the first 200 pupils. A nurse-role API test found a
  synthetic pupil beyond the first page by both name and admission number.
  Clinical-record lists and follow-up lists/exports now record access for each
  learner returned. Medical edits now validate follow-up dates, linked learners,
  allergies and safety instructions, and record the editor. The focused medical
  tests, frontend lint and production build passed. These UI changes still need
  a nurse browser journey; the attempt to start its isolated frontend was
  blocked by an automatic policy review, so no browser success is claimed.
- A further medical access review found that read-only alert users could omit
  the class filter and see alerts outside their assigned classes. The code now
  limits those users to active enrolments in their current assigned classes,
  including the direct alert register. The school must review its staff role
  grants and class assignments. Focused API tests passed for assigned pupils,
  direct URLs, missing assignments and inactive enrolments.
- The complete backend suite ran successfully: 2,455 passed and five backup
  tests were skipped because the matching PostgreSQL client is unavailable.
  This was an automated test run, not browser coverage of every role or module.
- A later full run found an order-dependent test setup failure between two
  transactional billing tests: the first flush removed number sequences needed
  by the second. Their setups now restore the foundation data. The targeted
  run of both concurrency tests, role journeys, and currency tests passed.
  The final full regression run passed 2,475 tests, with the same five backup
  tests skipped because matching PostgreSQL client tools are unavailable.
- In an isolated browser, an administrator signed in and selected a published
  synthetic report card. The screen correctly distinguished an unmarked paper,
  an absence, a passing mark, and a zero-mark failure. The receipt register
  displayed a synthetic payment. The browser did not expose a usable print
  preview; printed layouts, card size and multi-page behavior remain unverified.
- Report cards now have a dedicated print action, and invoice, receipt,
  certificate and ID-card print layouts have been refreshed. Printed report
  cards, invoices and receipts use the current configured school name when
  available. New certificate designs support a preview and optional heading
  and footer; issued certificates snapshot those fields. Existing issues have
  only the snapshot fields saved when they were originally issued. Backgrounds,
  photographs and the remaining legacy layout controls are not yet rendered.
- Guardian portal report-card and fee-statement print areas now include the
  shared school-branded document heading. Frontend lint and the production build
  passed after this change. Browser print preview and paper output remain open.
- A sign-in form submitted before JavaScript was ready exposed its synthetic
  credentials in the URL. Sign-in and password-related forms now use POST as
  their native fallback, and the rendered login form was checked for that
  method. Normal JavaScript-driven sign-in succeeded in the isolated browser.
  No live school credentials were used for this test.
- The school-settings test file and certificate service/API tests were rerun
  after the above backend changes. Frontend unit tests, focused lint and a
  production build were also run. Broader browser and school acceptance tests,
  physical printing, backup restore verification, and Paynow sandbox checkout
  remain open.
- Receipt allocation now locks the payment before the invoice, including in
  automatic allocation and reversal. A concurrent test with two invoices
  confirmed that only one allocation can spend the same receipt balance;
  billing service and API tests also passed after the change.
- Login, access to four sensitive module areas, and logout were checked through
  the API for all nine seeded roles. These are scoped access smoke checks, not
  complete browser journeys for every role.
- Currency audit: future base-currency changes now update the school profile,
  and the school-profile API cannot independently reassign that pointer. A
  new safeguard locks monetary tables and refuses a change when rates or
  nonzero monetary records exist, including soft-deleted records. Currency
  service and API tests passed against the change. The local profile and active
  base both currently say USD. A base-currency change should be planned with
  the school's accountant during a quiet maintenance window; it is not an
  automatic currency conversion.
- Library audit: newly recorded losses now reduce the copy count, including to
  zero, so a lost physical copy will not be offered for lending again. The new
  library migration was tested in an isolated database and applied locally.
  Existing counts may have been manually
  corrected, so historical losses are not automatically subtracted; those
  records still need reconciliation when present. The local database had no
  recorded lost loans when checked. Library API and service tests, including
  concurrent borrowing limits, passed in the isolated database. Book removal
  locks the catalogue record while checking for loans; the library API tests
  passed again after that change.
- Authenticated API journeys passed for lending and returning a book across
  librarian and administrator accounts, and for a cashier payment reviewed by
  an accountant; both checked that a teacher was denied access.
- The librarian portal now has controls to add books, register learner or staff
  members, issue books and mark a lost copy. In an isolated browser a librarian
  created a book and learner membership, issued and returned it, reloaded to
  confirm availability, then issued it again and marked it lost. The catalogue
  showed zero copies available afterward. Loan search and pagination were added
  after this browser pass. Staff-member registration, multi-page navigation and
  other failure cases still need a browser pass.
- In the isolated cashier browser, a payment was recorded and automatically
  allocated to an invoice; the revised paid amount and balance persisted after
  reload. A sign-out routing race was fixed and the next librarian login opened
  the librarian portal rather than the cashier's previous page. Print preview
  remains unverified.
- HR can now add leave types and submit a staff leave request from the leave
  page. In an isolated browser an HR officer created a synthetic leave type,
  submitted a three-day request, approved it, and searched the approved list.
  Leave requests and decisions now lock the employee record to prevent
  concurrent overlaps or excess approvals; requests crossing a calendar year
  must be split so the correct annual entitlement is used. Payroll service and
  API tests, including the concurrent cases, passed. HR can now set individual
  annual entitlements from the leave page. The API refuses allocations or
  default reductions that would fall below already approved leave, and
  concurrency tests cover an approval racing an entitlement reduction. Invalid
  balance-query parameters return 400 rather than a server error. Payroll tests,
  frontend lint and a production build passed. The new entitlement form and
  additional leave cases still need browser testing; historical leave data and
  the school's leave policy also need review.
- A later full backend regression passed, and the archived-staff leave changes
  passed focused tests in a separate database. The illustrated guide was updated
  with current portal, homework, library, leave and payment-review instructions;
  its existing screenshots predate some newer controls.

## 2026-11-15

- **Account and sign-in:** cookie/CSRF login, logout, required password change,
  reset-token invalidation and disabled-account reset rejection covered by API
  tests. A synthetic administrator signed in through the browser. The generated
  API schema identifies the custom authenticator as a session cookie. Email
  delivery and a complete browser password-reset flow still need verification.
- **Homework:** created an assignment in the browser with an uploaded sample
  file, downloaded that file, saved an evaluation and reloaded to verify it
  persisted. API tests cover upload validation and anonymous download refusal.
  Additional roles, files and failure cases still need browser testing.
- **Certificates and ID cards:** a synthetic learner ID design was created and
  issued in the browser; selected fields were recorded. API tests cover the
  metadata, audience validation and issued-card snapshot. The print dialog did
  not produce an inspectable preview in the in-app browser, so output layout,
  physical dimensions, and printing in a normal browser remain to be verified.
  Older cards created before snapshots have no saved card details to reprint.
- **Billing and reports:** added print views for invoices, receipts, learner
  statements and the financial statement pack, plus a general current-page
  print action. Decimal formatting tests cover large amounts and significant
  fractional digits. Realistic multi-page print output and school-data
  reconciliation remain open.
- **Downloads:** pagination and file-input reset improved. The automated
  download and billing suites plus fee-to-ledger integration passed; role-based
  sharing and repeated upload need a browser pass.
- **Dashboard, analytics and knowledge assistant:** verified the dashboard,
  navigation search, analytics series selection, and permission-scoped guide
  with follow-up questions in a browser using synthetic data. Seven assistant
  API tests passed, including a mocked AI provider request and fallback. The
  optional AI connection is disabled by default; a live provider request and
  school acceptance testing remain open. Individual module redesigns and
  mobile layout checks are also still needed.

Automated results: the full backend suite passed 2,411 tests with five backup
tests skipped because matching PostgreSQL client tools were unavailable. The
30 certificate API tests passed again after the latest snapshot change.
The 18 authentication tests passed after the API schema change. The frontend
unit tests, TypeScript check, lint and production build passed.
School UAT remains open. See `UAT.md` for school-data and cutover checks.

## Role portal work in progress

- Login now opens a role-oriented portal unless a safe return path was supplied.
  Users with multiple recognised staff roles can switch their portal home; their
  effective permissions remain the union granted to their account.
- Learner and guardian accounts have a read-only, server-scoped overview of
  current linked enrolments, recent homework and attendance, and released exam
  results. Homework attachments use a separate scoped download endpoint.
- Five personal-portal API tests passed, including cross-account isolation,
  unreleased results and attachment access across classes. Student, guardian,
  teacher and librarian login and portal landing pages were checked in a browser
  with synthetic data; the school leadership landing was also checked. Frontend
  TypeScript, lint and production build passed. These checks do not cover every
  role or every workflow.
- Linked students and guardians can open the current class timetable, paginate
  homework and attendance history, download authorised historical attachments,
  and view released report cards. Linked guardians can also view an all-years
  fee statement. Each detail view has a browser print action. Nine API tests
  passed, including ownership, exam release, guardian-only financial access,
  year/class isolation and historic file access. The guardian's timetable,
  homework history, report card and statement were checked in a browser against
  synthetic data. Actual print previews and paper output remain unverified.
- Released report cards from earlier linked enrolments are now listed by year.
  Ten personal-portal API tests passed, including previous-year access, denial
  of another learner and unpublished exams. TypeScript, lint and production
  build passed; the historical-card browser and physical print flows still need
  verification.
- This is not yet a complete portal implementation. Online payments,
  school-specific financial-sharing
  rules, detailed role-specific workflows, accessibility/mobile review and
  end-to-end checks for every role remain open. All active linked guardians can
  currently see the linked learner's fee statement; the school must review
  guardian links and that access policy before issuing accounts.

## Portal account setup

- Administrators with user-approval and the relevant learner/guardian change
  permissions can create a linked portal login from an existing learner or
  guardian record using a temporary password. The account must change that
  password at first sign-in. Duplicate accounts and inactive records are
  refused; account creation is audited. Administrative password resets also
  require a password change on the next login.
- Guardian links now require the guardian add permission. Account and learner
  API tests cover setup, denied permissions, password validation, duplicate and
  inactive records, and a guardian's first login, password change and linked
  portal access. Setup controls were inspected in an isolated browser session;
  the credential-entry step was exercised through API tests, not in the UI.
- A learner admitted without a login can receive one later on the learner
  record. For a newly linked guardian, create the login on the learner record
  or Guardians register. Existing accounts can be reset from Administration >
  Users. Review guardian-to-learner links before granting portal access.

## Online payment preparation

- Paynow Zimbabwe with EcoCash has been selected. Signed-status verification and
  persistent attempt/reconciliation primitives passed 15 synthetic tests,
  including duplicate provider references, simultaneous posting and retry after
  a posting failure. They are not exposed through checkout and do not initiate
  payments. Live gateway communication, guardian checkout, payment allocation,
  full callback recovery and sandbox testing remain open. See
  `PAYNOW_INTEGRATION.md`.
- Initiation helpers now produce signed exact-cent EcoCash requests and validate
  signed responses and narrowly restricted polling URLs. A bounded transport
  supports initiation, polling and merchant trace without automatic retries.
  The 36 offline and mocked tests passed, including Paynow's published hash
  example, hostile URLs and timeouts. These functions are not yet wired to a
  configured account, durable checkout flow or user interface.
- The initiation marker is now stored before the network call, so concurrent
  starts and retries after an uncertain result cannot silently send twice. The
  additive database migration was applied locally. Mocked database tests cover
  the state transitions and concurrent starts. Internal trace and poll recovery
  tests passed in a separate test database: signed matching paid statuses can
  be confirmed, but recovery does not issue a receipt. Checkout, automatic
  settlement and real provider testing remain open.
- The Paynow callback parser checks that the reference belongs to a started
  attempt before verifying a signed status. Its HTTP receiver and optional
  posting of an unallocated receipt are separately disabled by default.
  Synthetic tests cover retries, tampering, currency mismatches and request size.
  Sandbox testing, invoice allocation and the checkout interface remain open.
- Payment attempts now record the merchant currency and refuse initiation or
  posting when it differs from the school base or the school currency setting.
  Focused payment and currency tests passed, including simultaneous attempt
  creation and a base-currency change. The additive migration was applied locally.
  The merchant account's actual currency has not yet been verified with Paynow.
- Verified dispute and refund updates are now recorded once and block automatic
  settlement. A payment-permission-scoped Online Payment Review page lists them;
  a recorded receipt is not automatically reversed. The API role tests, frontend
  lint and production build passed. A complete reversal and resolution workflow,
  browser verification and Paynow sandbox testing remain open.

## Homework submissions

- A learner can submit one written answer and/or one validated attachment for a
  current-class assignment. The allocated subject teacher or an administrator
  can review submissions and download files. Submitted files are stored outside
  public media and included in media backups. Late work is accepted; replacement
  or resubmission is not yet supported.
- In an isolated browser, a synthetic student submitted an answer and an
  allocated teacher reviewed it and saved an evaluation, which persisted after
  reload. API tests cover duplicate submissions, other learners, guardian access,
  teacher allocation, file access and file validation. Browser upload/download
  and backup restoration of submission files still need an end-to-end check.
