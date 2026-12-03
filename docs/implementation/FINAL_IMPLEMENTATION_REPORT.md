# Implementation report — work in progress

## 18 November checkpoint: admissions and examination access

Draft edits, including contact and consent replacements, now require a
monotonically increasing application revision. Individual consent decisions
require their record ID and revision, or two nulls for a new decision. Older
clients must be updated. The learner suite passed 129 tests. Migrations
`learners.0008` and `learners.0009` were applied only to an isolated test database.

Marks sheets, marks entry and individual results now require an active subject
allocation matching the exam year, class and subject, unless the user has exam
approval authority. Full class results and report cards require a class-teacher
assignment or exam approval. The marks-writing service also checks the caller's
permission when a user is supplied. The report-card endpoint and service also
reject mismatched exam and enrolment years. These changes can affect existing staff;
school role and assignment review is needed before deployment. Browser testing,
other reporting routes and school policy acceptance remain open.

The named-learner attendance/performance analysis now applies the same class
assignment boundary, or requires exam approval for school-wide access. The
affected analytics, examination and personal-portal suites passed 167 tests.
The exam and analysis screens explain assignment denials, and only offer CSV
export after a successful report load. Frontend lint and production build passed;
browser testing is still outstanding.

Direct receipt instance deletion now uses the locked billing safeguard. Receipt
queryset bulk deletion and hard deletion are disabled, including through the
base manager. The change includes migration `billing.0009`. Billing and currency
suites passed 304 tests, followed by 18 focused tests after a cross-database
guard. Direct SQL, queryset updates and audited financial correction and reversal
workflows remain open. A subsequent full isolated regression passed 2,767 tests.

A read-only Receipt Exceptions page and API now flag a limited set of historical
deleted-receipt and allocation anomalies for an accountant. Access requires
billing report and journal permissions, and the visible page can be printed.
The billing suite passed 227 tests. The report makes no changes and does not
prove reconciliation; browser, print and accountant acceptance remain open.
The subsequent isolated full regression passed 2,773 tests without skips.

Allocation service operations now preserve before/after events and actor
snapshots. Staff changes and reversals require a reason and the allocation
revision the editor viewed. The receipt page provides controls for permitted
staff, and Allocation History provides a read-only, printable list. These
changes add `billing.0010`–`0012` and have not been deployed. They do not
provide maker-checker approval, refunds or ledger reversal; old unrecorded
history and direct database changes cannot be reconstructed. Browser, physical
print and school financial acceptance remain open. The latest complete isolated
backend regression passed 2,784 tests without skips.

The learner suite passed 129 tests after the revision changes. The subsequent full
backend run had 2,752 passes, 1 failure and 9 skips: a payroll concurrency
worker's PostgreSQL connection closed unexpectedly. A subsequent isolated full
regression using matching PostgreSQL tools and local Mailpit passed 2,784 tests
without skips; the earlier connection closure remains unexplained. Frontend
unit tests, lint, TypeScript and production build passed.
See [test results](TEST_RESULTS.md)
for failures, commands and limits. Production readiness is not established.

Updated 2026-11-17. This is a checkpoint, not a final acceptance report.

The existing system uses Django/DRF, PostgreSQL, Redis/Celery and a Next.js
frontend. The initial audit found broad existing functionality alongside gaps
in admission policy, payments, realistic role journeys, document printing and
backup recovery. The workspace contains extensive pre-existing uncommitted
changes, which have been preserved.

This milestone adds a shared persistent private-upload volume to the production
Compose configuration and prepares the image directory for the non-root user.
It also excludes common secret, upload and dump paths from the backend build
context and local environment files and host dependencies from the frontend
build context. A checksum-verified media staging command refuses unsafe archive
members and existing destinations. Database backup counts and financial
totals use the same exported snapshot as the dump; media remains separate.
Duplicate homework submissions and invalid portal-history requests now return
the standard API error envelope. Backup errors now classify common failures
without returning raw PostgreSQL stderr; the previous connection closure remains
unexplained. A synthetic knowledge-assistant injection test
and a test-only GitHub Actions workflow were added; the workflow has not run on
GitHub.

Password reset still uses an emailed token rather than a reset link. Its
misleading API wording was corrected; a synthetic SMTP token-reset and login
journey passed against a disposable local mail catcher. Actual production
delivery and browser acceptance remain open.

Admission applications now support school-configured document requirements for
submission and approval, including optional verification. The default is an
empty rule set; no school policy has been assumed. Focused learner tests passed,
but policy-management UI, retention, malware scanning and school acceptance
remain. The existing direct-enrolment path does not enforce these application
rules. See [admission requirements](../ADMISSION_REQUIREMENTS.md).
It corrects outdated production backup guidance and explicitly documents safe
migration before changing an existing deployment. No deployment or migration of
school data was performed. That earlier milestone added no database migration
or API endpoint; the later checkout adds both in the repository only. Compose syntax and a synthetic two-container volume test
passed; the actual backend image build stalled while fetching package indexes,
so actual-image runtime persistence remains unverified. See
[test results](TEST_RESULTS.md) for evidence and limitations.

Subsequent work prevents duplicate homework uploads from leaving a file in
the tested race, preserves files if commit outcome is uncertain, and exposes
uncertain Paynow attempts in the existing read-only finance review queue.
Focused tests passed (37 homework/portal/storage, 43 Paynow); frontend lint,
TypeScript and build passed. The full regression predates these changes.

On 18 November, learner portals were extended to display each learner’s own
submitted homework and permitted file link; guardian and unrelated-learner
access remained restricted in focused API tests. Admission creation now
captures transfer and academic details, shows readable year, term and class
names, and clears prior acknowledgement when appropriate. Approval integrity errors distinguish the learner/year
constraint from unrelated failures. Browser acceptance remains outstanding.

After the user authorized the changes, ordinary exam creation and edits now
require the existing approval permission to change publication status. Receipt
API and Django admin deletion now refuse linked allocations, online payments or
ledger entries; existing receipt financial fields are protected from ordinary
edits, while note editing remains available. Allocation routes now share
balance and learner checks. Synthetic report-card, billing and concurrency
tests passed. The full billing run had 186 passes and one expected failure for
a pending admin-creation decision. The user then authorized disabling that path;
48 focused tests, a separate admin/API HTTP test, and then the full 188-test
billing suite passed. A mocked provider journey is not sandbox acceptance, and
raw ORM paths still need review.

A disabled-by-default guardian EcoCash checkout is implemented in development
with mocked provider coverage. Its migration was tested only in the isolated
test database; provider sandbox, browser and financial acceptance remain open.
Live settlement remains disabled in the default configuration. Production backup recovery, physical print output, external service
verification and school acceptance have not been demonstrated. See the
[master gap analysis](MASTER_GAP_ANALYSIS.md),
[implementation tracker](IMPLEMENTATION_TRACKER.md) and
[external dependencies](EXTERNAL_DEPENDENCIES.md).

Production readiness: **not established**. Continue the audit and work through
the outstanding requirements; do not treat this checkpoint as sign-off.

The initial analysis currently groups work into 23 findings: 6 implemented but
not fully verified, 13 in progress, 3 externally blocked and 1 blocked by the
environment. No finding has been marked verified or not applicable. These are
grouped findings, not a completed item-by-item count of every master-prompt
requirement. A later local backend regression passed **2,648 tests**, with the
opt-in SMTP test skipped; that SMTP flow and six backup diagnostic cases then
passed separately. The full regression began before the backup diagnostics
change. Frontend unit tests, TypeScript and lint passed. These checks do not
establish browser or production acceptance.
