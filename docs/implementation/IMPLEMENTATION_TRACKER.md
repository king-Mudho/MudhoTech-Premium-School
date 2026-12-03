# Implementation tracker

Updated 2026-11-17. IDs and detailed audit fields are in
[master gap analysis](MASTER_GAP_ANALYSIS.md). Statuses are deliberately
conservative; the tracker is not the entire master-prompt inventory yet.

| ID | Status | Files changed / tests | Result and remaining action |
|---|---|---|---|
| ADM-01–05 | IN PROGRESS | `apps/learners/document_policy.py`, admission serializer/UI, tests and existing admission tracker | Transfer details, consent reset, private-upload failure handling, application/document pagination and missing-file verification are implemented. Single-consent updates and optional stale-edit checks now protect the current editors; the 126-test learner suite and frontend build passed. Older clients can omit version checks; policy management, retention and browser journeys remain. |
| PAY-01–02 | IN PROGRESS | Paynow services, finance review API/UI and tests | The queue includes uncertain sends; approved API/admin receipt guards and safer allocation endpoints have focused tests. Disabled guardian checkout has mocked replay, CSRF, callback and concurrency coverage; a 205-test billing run and later 52-test focused run passed. Audited correction, sandbox, browser and financial acceptance remain. |
| QA-01 | IN PROGRESS | Existing role test matrix | Full journeys remain. |
| QA-02 | BLOCKED ENVIRONMENT | Prior automatic review | Isolated nurse frontend launch reported blocked by policy; do not bypass. |
| HW-01 | IMPLEMENTED | `apps/homework/submission_views.py`, `apps/core/tests/test_personal_portal.py` | 37 focused portal/homework/storage tests passed, including concurrent uploads and uncertain commit; browser acceptance and orphan review remain. |
| POR-01 | IMPLEMENTED | `apps/core/views.py`, `apps/core/tests/test_personal_portal.py` | Learners can review their own submitted answers and files; linked guardians and unrelated learners do not receive those contents in focused API tests. Browser acceptance remains. |
| AUTH-01 | IN PROGRESS | `apps/accounts/views.py`, `apps/accounts/tests/test_auth.py`, `apps/accounts/tests/test_reset_smtp_integration.py` | Local synthetic SMTP token-reset and login passed. A reset link, browser flow and production delivery remain unverified or unimplemented. |
| DOC-01 | IN PROGRESS | Existing print templates | Preview and physical acceptance remain. |
| BAK-01 | IMPLEMENTED | `infra/docker-compose.prod.yml`, `infra/Dockerfile.backend`, `docs/PRODUCTION.md`; Compose validation and synthetic two-container volume drill | Fixture sharing passed. Actual backend image runtime and safe existing-deployment migration remain unverified. |
| BAK-02 | IN PROGRESS | `apps/core/backup.py`, `apps/core/media_restore.py`, `stage_media_restore.py`, synthetic tests | Database dump and manifest use one snapshot; concurrent learner/payment and restore tests passed. Media is separate; full application recovery and school-data drill remain. |
| BAK-03 | IN PROGRESS | `apps/core/backup.py` | One transient `pg_dump` connection closure remains unexplained. Safe failure categories were added and six dedicated tests passed; the original cause remains unknown. |
| SEC-01 | BLOCKED EXTERNAL | Existing private storage | Verify and migrate each installation's own files with authorisation. |
| SEC-02 | IMPLEMENTED | `backend/.dockerignore` | Synthetic excluded-path fixture passed; full backend image build stalled while downloading package indexes and remains unverified. |
| SEC-03 | IMPLEMENTED | `frontend/.dockerignore` | Synthetic fixture excludes `.env.local`, `node_modules` and `.next`; actual frontend image build remains unverified. |
| OPS-01 | BLOCKED EXTERNAL | UAT and deployment guides | School, provider and hardware acceptance remain. |
| CI-01 | IMPLEMENTED | `.github/workflows/ci.yml` | YAML parsed locally; first hosted run and resulting logs remain to be reviewed. No workflow was published or run remotely. |
| AI-01 | IN PROGRESS | Existing knowledge assistant tests | Further adversarial and approved live-provider validation remain. |
| UX-01 | IN PROGRESS | Existing frontend and guide | Mobile, role browser tests and refreshed screenshots remain. |

No school records were changed, no production deployment was made and no live
payments or refunds were enabled in this milestone.

## Critical journeys

| ID | Journey | Status | Evidence and remaining action |
|---|---|---|---|
| J-A | Admission through billing | IN PROGRESS | Application, guardian, documents, consent, approval and invoicing have focused tests; complete staged browser journey and school policy acceptance remain. |
| J-B | Guardian Paynow payment | BLOCKED EXTERNAL | Disabled guardian checkout and provider primitives have synthetic tests; browser, authorised sandbox and financial acceptance remain. |
| J-C | Academics through report card | IN PROGRESS | A synthetic teacher-to-learner/guardian report-card journey and approval-bypass checks passed; browser journey, published-mark correction policy and document snapshots remain. |
| J-D | Homework | IN PROGRESS | Synthetic learner submission and teacher review passed; full browser upload/download and any approved resubmission policy remain. |
| J-E | Library | IN PROGRESS | Synthetic issue, return and loss browser journey exists; staff membership, other cases and full acceptance remain. |
| J-F | HR and payroll | IN PROGRESS | Leave API and a synthetic browser journey exist; entitlement browser and payroll integration cases remain. |
| J-G | Medical referral | IN PROGRESS | Medical API permission checks exist; admission-to-medical referral, consent and nurse browser journey remain. |
| J-H | Backup and restore | IN PROGRESS | Synthetic PostgreSQL restore and staged public/private files passed; full restored-app exercise and authorised school-data drill remain. |
| J-I | Role permissions | IN PROGRESS | Seeded-role API smoke checks exist; exhaustive object/action and browser coverage remains. |
| J-J | Documents and printing | IN PROGRESS | Generation and some synthetic document checks exist; browser print preview, physical output and school acceptance remain. |
