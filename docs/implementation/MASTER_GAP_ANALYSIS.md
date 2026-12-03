# Master gap analysis

Initial audit: 2026-11-17. This is an initial set of grouped findings, not a
completed audit of every requirement in the supplied master prompt. Status is
not inferred from the presence of code. Existing uncommitted work is preserved.

Architecture observed: Django 5.2 / DRF / PostgreSQL, Django migrations,
session-cookie and CSRF authentication, module-action permissions, Redis and
Celery, Next.js / React / TypeScript and TanStack Query. Public and private
files use separate roots; production Compose runs API, worker and beat from one
image. SMTP is configured for production. OpenAPI is exposed by drf-spectacular.
The checkout has extensive pre-existing changes; recent Git history includes
`7a3e058`, `7d45748`, `48e8f05`, `f44731d`, `8d01b86`.

Each row is one grouped finding; database, API and UI columns describe expected
work, not a promise that the final design has been chosen.

| ID | Module and requirement | Current implementation / missing functionality | Files | Database | API | Frontend | Permissions | Tests | Dependencies | Risk | Status | Evidence |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ADM-01 | Complete admission stages | Draft/review/decision exist; full staged workflow and policies remain | `apps/learners`, `features/learners` | Review | Review | Staged flow | Admissions roles | End-to-end | School policies | High | IN PROGRESS | `../ADMISSION_REQUIREMENTS.md` |
| ADM-02 | Direct enrolment controls | Direct path remains; school policy unselected | `apps/learners/services/enrolment_service.py` | Possible policy/audit | Enforce selected policy | Exceptions UI | Explicit authority | Bypass and compatibility | School policy; authorisation to change security controls | High | BLOCKED EXTERNAL | Admission requirements |
| ADM-03 | Identity, guardians, academics and health | Basic fields and links exist; structured fields, restricted referral and policies remain | `apps/learners`, `apps/medical` | Additive design | Permission-scoped | Forms | Least privilege | Role and object access | School rules and security-control authorisation | High | IN PROGRESS | Admission requirements |
| ADM-04 | Document and consent policies | Private uploads and versioned decisions exist. Environment-configured document rules now support conditional submission/approval and verification checks, with no default requirements. Admin policy UI, retention and approved consent text remain | `apps/learners/admission_documents.py`, `apps/learners/document_policy.py`, `features/learners` | Policy/version models | Policy checks | Policy admin UI | Existing document access | Upload/review/retention | Approved policies; scanner infrastructure | High | IN PROGRESS | `TEST_RESULTS.md`, admission requirements |
| ADM-05 | Boarding, transport and fees | User-selected allocation and invoicing exist; full downstream arrangements incomplete | `features/learners`, `apps/billing`, `apps/dormitory`, `apps/transport` | Assess | Reuse services | Complete flow | Separate module grants | Integrated journey | School fee rules | High | IN PROGRESS | Admission requirements |
| PAY-01 | Paynow/EcoCash checkout | Disabled guardian checkout and callbacks have mocked tests; provider sandbox and financial acceptance remain incomplete | `apps/billing/paynow*`, `services/paynow*` | Review attempt records | Authenticated initiation/status | Guardian checkout | Guardian object scope | Mock and sandbox | Merchant account, sandbox, currency | Critical | IN PROGRESS | `../PAYNOW_INTEGRATION.md` |
| PAY-02 | Reconciliation and reversals | Review queue, validated allocation routes and user-approved receipt API/admin guards exist; audited correction, dispute, refund and reversal resolution remain incomplete | `apps/billing` | Assess ledger/audit | Staff actions | Review UI | Maker/checker | Idempotence, race, accounting | Provider and financial acceptance | Critical | IN PROGRESS | Paynow integration |
| QA-01 | Role and module journeys | Role API tests and some synthetic browser journeys exist. A synthetic teacher/admin/learner/guardian report-card journey passed; full role/module browser coverage remains incomplete | `apps/*/tests`, `frontend` | Synthetic fixtures | Boundary tests | Browser tests | All roles | Journeys A–J | Browser environment and UAT | High | IN PROGRESS | `../ROLE_TEST_MATRIX.md` |
| QA-02 | Isolated nurse browser run | Prior isolated frontend launch rejected by automatic approval review | Test environment | None | None | Browser run | Preserve existing controls | Nurse journey | Approval review previously reported blocked by policy | Medium | BLOCKED ENVIRONMENT | `../TESTING_PROGRESS.md` |
| HW-01 | Submission feedback | Duplicate submissions use the API error envelope; database uniqueness is established before a file is written, with conservative failure cleanup | `apps/homework/submission_views.py`, `apps/core/tests/test_personal_portal.py` | None | Consistent 409 response | Existing client displays message | Existing learner scoping | Duplicate submission and role boundaries | Browser acceptance | Low | IMPLEMENTED | Focused API tests passed; browser check pending |
| POR-01 | Portal validation feedback | An unsupported personal-history kind returned an unwrapped error that the frontend could not display correctly. It now uses the common error envelope | `apps/core/views.py`, `apps/core/tests/test_personal_portal.py` | None | Consistent 400 response | Existing client displays message | Existing learner scoping | Invalid input and cross-user checks | Browser acceptance | Low | IMPLEMENTED | Focused API suite passed; browser check pending |
| AUTH-01 | Password reset email | The API said it sent a link while email and UI use a pasted token. Wording is corrected; a synthetic SMTP token-reset and login journey passed against local Mailpit | `apps/accounts/views.py`, `apps/accounts/tests/test_auth.py`, `apps/accounts/tests/test_reset_smtp_integration.py` | Existing token table | Existing endpoints | Existing token-entry form | Existing token rules unchanged | Local SMTP, expiry, replay, browser | Production mail service and user acceptance | High | IN PROGRESS | `TEST_RESULTS.md`; a reset link is not implemented |
| DOC-01 | Print outputs | Templates exist; physical output, preview, some certificate rendering and reconciliation remain | `frontend/src/features/certificates`, report pages | Preserve snapshots | Existing | Print controls | Existing module permissions | Preview, print and long data | Physical printer and school data | Medium | IN PROGRESS | Testing progress |
| BAK-01 | Private uploads in production | Private roots default outside `/app/media`; production Compose previously lacked a persistent shared volume. Repository configuration now mounts one; no deployment or existing-data migration performed | `infra/docker-compose.prod.yml`, `infra/Dockerfile.backend`, `../PRODUCTION.md` | None | None | None | Preserve private storage controls | Compose config; container persistence drill | Docker environment; deployment owner for migration | Critical | IMPLEMENTED | Compose config validation; runtime persistence not yet verified |
| BAK-02 | Backup restore and consistency | A staging command verifies checksums and refuses unsafe entries. Database dump and manifest now share a PostgreSQL snapshot; synthetic concurrent-write and restore tests passed. Media is not atomic with the database; full application recovery remains | `apps/core/backup.py`, `apps/core/media_restore.py` | Synchronized snapshot | Management commands | Not required | Operator controls | Full isolated recovery and app startup | School backup needs approval | Critical | IN PROGRESS | `TEST_RESULTS.md` |
| BAK-03 | Backup failure diagnostics | A transient `pg_dump` failure exposed only its final stderr line. Diagnostics now classify common failures without exposing raw stderr; six synthetic cases passed and the original cause remains unknown | `apps/core/backup.py` | None | Operator command | None | Restricted operator logs | Sanitisation and failure tests | Reproduction or safe classification design | Medium | IN PROGRESS | `TEST_RESULTS.md` |
| SEC-01 | Legacy private homework migration | This installation had no old files or attachment records at the previous check; other installations may have data | `apps/homework/storage.py` | Inventory references | Existing download | None | Preserve access controls | Copy/hash/rollback | Per-installation authorisation | High | BLOCKED EXTERNAL | `../ADMISSION_REQUIREMENTS.md` |
| SEC-02 | Docker build context | The backend Dockerfile copies its context; no `.dockerignore` existed. Common secret, uploaded-file and dump paths are now excluded; a synthetic fixture passed but the actual backend build stalled | `backend/.dockerignore`, `infra/Dockerfile.backend` | None | None | None | Preserve secret boundaries | Inspect actual built image | Docker build environment | High | IMPLEMENTED | `TEST_RESULTS.md` |
| SEC-03 | Frontend Docker context | The frontend Dockerfile copies its context; no `.dockerignore` existed, so local environment files and host dependencies could enter the build. A new ignore file excludes those paths | `frontend/.dockerignore`, `infra/Dockerfile.frontend` | None | None | Container build | Preserve secret boundaries | Synthetic context and actual image build | Docker build environment | High | IMPLEMENTED | Synthetic fixture passed; actual image build remains |
| OPS-01 | Real acceptance and deployment | No school-data reconciliation, live email verification, production restore, physical printing or deployment acceptance demonstrated | `../UAT.md`, `../PRODUCTION.md` | No production changes | No live operations | School UAT | School-approved roles | Real-world checks | School, provider, hardware and deployment owner | Critical | BLOCKED EXTERNAL | UAT and production guidance |
| CI-01 | Automated regression | No CI workflow was present. A GitHub Actions workflow now runs backend and frontend checks with a synthetic PostgreSQL instance and ephemeral credentials; it has not run on GitHub | `.github/workflows/ci.yml` | Test database only | Existing | Build/lint/tests | Read-only repository token | Hosted workflow run | GitHub runner and repository activation | Medium | IMPLEMENTED | YAML parsed locally; hosted execution pending |
| AI-01 | Knowledge assistant | Built-in permission-scoped guide exists. A synthetic guide-mode injection request did not reveal a synthetic learner or an unauthorised billing link; live AI and broader adversarial testing remain | `apps/core/knowledge.py`, `apps/core/tests/test_knowledge.py`, `features/knowledge` | None | Existing | Existing | Preserve scopes | Additional role/injection tests | Approved AI account and policy for live use | High | IN PROGRESS | `TEST_RESULTS.md` |
| UX-01 | Responsive layouts and documentation | Some screens and guide exist; remaining mobile and user acceptance, up-to-date screenshots pending | `frontend/src`, `../build_user_guide.py` | None | Existing | Review | Role-specific | Viewports and browser | Users and approved browser environment | Medium | IN PROGRESS | Testing progress |

The historical production document contains earlier restore and migration
examples; school-specific numbers in it are not current acceptance evidence.

## Master prompt requirement cross-reference

These links map the numbered functional requirements to the grouped findings
above; they do not imply the full detailed audit is complete. Fields not yet
investigated remain subject to further code inspection.

| Requirement | Grouped finding | Status |
|---|---|---|
| 5 Nine-stage admission | ADM-01 | IN PROGRESS |
| 6 Direct enrolment | ADM-02 | BLOCKED EXTERNAL |
| 7 Learner identity | ADM-03 | IN PROGRESS |
| 8 Guardian management | ADM-03 | IN PROGRESS |
| 9 Address and previous school | ADM-03 | IN PROGRESS |
| 10 Medical referral | ADM-03 | IN PROGRESS |
| 11 Admission documents | ADM-04 | IN PROGRESS |
| 12 Consent management | ADM-04 | IN PROGRESS |
| 13 Boarding and transport | ADM-05 | IN PROGRESS |
| 14 Admission billing | ADM-05 | IN PROGRESS |
| 15 Checkout | PAY-01 | IN PROGRESS |
| 16 Payment configuration | PAY-01 | IN PROGRESS |
| 17 Payment state machine | PAY-01 | IN PROGRESS |
| 18 Reconciliation and receipts | PAY-02 | IN PROGRESS |
| 19 Refunds and disputes | PAY-02 | IN PROGRESS |
| 20 Role verification | QA-01, QA-02 | IN PROGRESS |
| 21 Module workflows | QA-01 | IN PROGRESS |
| 22 Email and password reset | QA-01, OPS-01 | IN PROGRESS |
| 23 Document generation | DOC-01 | IN PROGRESS |
| 24 Print layouts | DOC-01 | IN PROGRESS |
| 25 Document history | DOC-01 | IN PROGRESS |
| 26 Financial reports | DOC-01, PAY-02 | IN PROGRESS |
| 27 Backup and restore | BAK-01, BAK-02 | IN PROGRESS |
| 28 Restore testing | BAK-02, OPS-01 | IN PROGRESS |
| 29 Backup consistency | BAK-02 | IN PROGRESS |
| 30 Private file storage | BAK-01, SEC-01 | IN PROGRESS |
| 31 Production readiness | OPS-01 | IN PROGRESS |
| 32 Frontend | UX-01 | IN PROGRESS |
| 33 Responsive design | UX-01 | IN PROGRESS |
| 34 Knowledge assistant | AI-01 | IN PROGRESS |
| 35 User documentation | UX-01 | IN PROGRESS |
