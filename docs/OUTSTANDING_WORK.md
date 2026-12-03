# Outstanding work

Updated: 20 November 2026. This is a work list based on the project records and
recent implementation, not a production sign-off or a guarantee that every
possible defect has been identified. Completed features may still need the
acceptance tests listed below. Use synthetic data for development tests.

## 1. Admission and enrolment

- [ ] Complete the nine-stage admission workflow and test it from learner
  creation through guardian linking, review, approval, enrolment and billing.
- [ ] Decide and enforce the school's rules for the existing direct-enrolment
  path, which currently does not require an admission application approval.
- [ ] Add appropriately protected learner identity numbers, photograph
  capture and learning-support information. Route health information through
  permission-controlled medical records instead of general learner fields.
- [ ] Complete guardian contact preferences, legal guardianship and collection
  authority. A linked fee-responsible guardian can already be recorded.
- [ ] Add structured residential address fields and complete previous-school,
  transfer and conditional primary/secondary academic details, including
  relevant results, subjects and pathways.
- [ ] Add a permission-checked admission referral to the medical module and
  complete the associated health-consent workflow.
- [ ] Complete policy administration and retention for admission documents.
  Environment-configured conditional required-document checks are implemented
  with an empty default; the school has not chosen a policy. Review the older learner-document feature separately;
  admission documents use a different private store. File content scanning and
  a school-data recovery drill remain open.
- [ ] Have the school provide and manage the actual consent documents, policy
  text and versions. Review recording, withdrawal and historical evidence for
  each consent. Older application events cannot be backfilled with details
  that were never captured.
- [ ] Audit direct database write paths and perform browser acceptance for the
  new admission revisions. Draft edits require `expected_revision`; individual
  consent decisions require `expected_consent_id` and
  `expected_consent_revision` (both null for a new decision). Older API clients
  must update these calls. Migrations `learners.0008` and `learners.0009` and
  coordinated frontend/backend deployment are required.
- [ ] Complete boarding and transport details, including bus, drop-off and
  authorised arrangements. Allocation and charging are separate actions.
- [ ] Determine whether a separate billing account is needed and implement it
  if required; verify fee responsibility, invoices and statements end to end.

Details and current boundaries: [Admission requirements](ADMISSION_REQUIREMENTS.md).

## 2. Paynow and EcoCash

- [ ] Complete the audited receipt correction and reversal workflow. The user
  approved a development safeguard: API and Django admin deletion now refuse
  receipts with allocations, online-payment links or ledger entries. Existing
  receipt financial fields are read-only in ordinary API and admin edits; notes
  remain editable. Direct Django admin receipt creation is disabled; normal
  billing creation remains available. Assess other internal ORM paths, and test
  real accounting policy and school acceptance before deployment.
  Direct receipt instance deletion now uses the same locked checks; receipt
  queryset bulk deletion and hard deletion are disabled. Ordinary queryset
  updates to financial and deletion fields are guarded; direct SQL and deliberate
  low-level bypasses remain outside that protection and need a separate audit.
  Django admin now blocks individual deletion of users referenced by receipt
  history, displays a deactivation explanation, and disables bulk user deletion;
  a synthetic admin test covers these paths. Review concurrency between account
  deletion and new receipt creation, and include this in browser acceptance.
  Allocation-service changes now record before/after events, actor snapshots and
  correction reasons; staff updates and reversals require the observed revision.
  The allocation history is not a receipt refund or ledger reversal and does not
  provide maker-checker approval. Earlier events cannot be backfilled.
  Existing deleted receipts and allocations require an authorised, read-only
  inventory and accountant-led reconciliation; no historical records were changed.
  A new read-only Receipt Exceptions screen identifies a limited set of
  suspicious deleted receipts and allocations for review. It does not prove
  ledger completeness, make corrections, or replace accountant reconciliation.

- [ ] Complete and validate the disabled-by-default guardian checkout. The
  development portal and scoped server endpoint have mocked tests; migration
  and browser testing, merchant configuration and sandbox acceptance remain.
- [ ] Verify the merchant account, currency, callback and polling behavior in
  the provider sandbox; test EcoCash success, failure, cancellation, timeout,
  duplicate notification and uncertain-initiation recovery.
- [ ] Complete allocation, reconciliation and staff recovery of confirmed
  payments and receipts, including balances that change during payment.
- [ ] Implement auditable refunds, disputes, reversals and case resolution;
  test financial and ledger effects with the school.
- [ ] Keep payment callbacks and settlement disabled until sandbox testing,
  configuration and financial acceptance are complete. Do not put merchant
  secrets in source control or chat.

The current callback and settlement primitives are disabled by default and have
synthetic coverage; they do not constitute a working online checkout. See
[Paynow integration](PAYNOW_INTEGRATION.md).

## 3. Role and module end-to-end testing

- [ ] Test complete browser journeys for administrator, teacher, cashier,
  accountant, librarian, nurse, HR officer, learner, guardian and superuser.
  Include denied access, cross-user access, validation, error recovery, reloads
  and persistence; then review the school's actual role grants.
- [ ] Test admissions, academics, attendance, examinations and historical
  report cards; guardian links and portal provisioning; homework assignment,
  submission, teacher review, uploads and downloads.
- [ ] Test billing, credits, allocation, statements and ledger reconciliation;
  staff, payroll and leave; library, inventory and uniforms.
- [ ] Test transport, boarding, sport, medical, discipline, messaging,
  downloads, website, helpdesk, reports, backup and restore.
- [ ] Verify email delivery and the entire password-reset journey in a browser.
- [ ] Verify remaining librarian staff-membership and failure cases, HR
  entitlement forms and nurse workflows in a browser; review historical library
  losses and leave records where the school has them.
- [ ] Decide whether homework replacement or resubmission is required and
  implement and test it if adopted. Verify attachment upload, download and restore.

Some synthetic API and browser journeys already passed, but they are not full
coverage. An earlier automatic approval review rejected starting an isolated
frontend for a nurse browser test, stating "blocked by policy"; that journey
remains unverified. See [role test matrix](ROLE_TEST_MATRIX.md) and
[testing progress](TESTING_PROGRESS.md).

## 4. Reports, cards, certificates and printing

- [ ] Complete the review of academic report access. Marks sheets, marks entry
  and the individual-result API now require a matching active teacher allocation
  in the paper's year, class and subject, unless the user has exam-approval
  authority. Aggregate class results and report cards now require a class
  teacher assignment in the exam year or exam-approval authority. This changes
  access for users without those assignments. Review other reporting routes,
  school policy, actual role grants and allocation data before deployment.
- [ ] Decide the school policy for correcting marks after publication.
  The marks API currently permits changes to published exams and family
  report cards use live results; published report snapshots and a separate
  correction approval workflow are not established.

- [ ] Test report cards, ID cards, certificates, invoices, receipts,
  statements and reports in normal browser print preview and on paper,
  including pagination, physical card dimensions and realistic school data.
- [ ] Complete and verify certificate backgrounds, photographs and remaining
  legacy design controls where the school needs them. Older issued cards may
  lack snapshots needed for faithful reprinting.
- [ ] Reconcile financial reports and printed statements against school records.

## 5. Backup, privacy and deployment

- [ ] Protect Download Center files at the storage and web-server boundary.
  They currently use `MEDIA_ROOT`; in the local XAMPP checkout that directory
  can fall under the web document root. An HTTP server configured to serve it
  directly can bypass the access-controlled fetch endpoint. Metadata now links
  to that endpoint, but this does not protect previously disclosed or guessed
  media paths. Before deployment, verify direct requests are denied and plan a
  checksum-verified migration of existing files to private persistent storage.
- [ ] Perform a controlled restore drill using a real school backup, including
  database, public uploads, private admission documents and private homework
  submissions; verify permissions, file contents and application behavior.
- [ ] Establish and test a general safe media restoration procedure. Synthetic
  staging recovery and database restore tests do not prove production recovery.
  `stage_media_restore` now verifies a media checksum and stages regular files
  into a new directory; it does not restore them into live storage or establish
  application-level recovery.
- [ ] Verify backup consistency and recovery with the school's approved data.
  New database backups collect control counts and financial totals from the
  same snapshot as `pg_dump`; media files are still archived separately.
- [ ] For installations with legacy homework files, copy and verify every file
  before changing `PRIVATE_HOMEWORK_ROOT`. This local installation had no
  attachment records or legacy homework files when the location was changed.
- [ ] Configure both private storage roots outside the web server document root
  with suitable filesystem permissions; check deployment, retention and access.
  The production Compose configuration now includes a shared private volume;
  existing container files need an authorised, verified migration before use.
- [ ] Complete school acceptance testing, staff permission review, data
  reconciliation, operational procedures and cutover checks in [UAT](UAT.md)
  and [production guidance](PRODUCTION.md).

## 6. Frontend, AI assistant and documentation

- [ ] Complete remaining module design and mobile-layout reviews with users.
- [ ] Test the optional AI provider connection with an approved account and
  the school's data-handling arrangements; it is disabled by default. Verify
  the permission-scoped built-in assistant with the school's staff.
- [ ] Update the illustrated user guide and screenshots after the admission,
  payment and remaining portal workflows are final, then validate the full
  instructions against the running system.

See [knowledge assistant](KNOWLEDGE_ASSISTANT.md) for the assistant's current
scope and configuration. It does not automatically read school database records.
