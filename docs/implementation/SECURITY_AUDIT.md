# Security audit — partial, not a production sign-off

Checkpoint: 18 November 2026. This is a record of selected reviewed boundaries,
not an exhaustive penetration test or approval of the school's actual roles.
See [outstanding work](../OUTSTANDING_WORK.md) and [test evidence](TEST_RESULTS.md).

| Finding | Current control / remaining risk |
|---|---|
| Admission draft, consent and contact edits | Draft edits require an application revision; individual consent actions require record ID and consent revision. Direct database writes can bypass revisions. Older clients and two migrations require coordinated deployment. The learner suite passed 129 tests. |
| Examination marks access | Marks sheets, entry and the individual-result API are scoped to active subject allocations for the exam year, class and subject, or exam-approval authority. Full class results and report cards require class-teacher assignment or exam approval. Other academic reporting routes, school role grants and browser journeys still need review. |
| Learner-level performance analysis | Custom roles with BI and source permissions could previously obtain class-level named learner data across the school. The endpoint now requires class-teacher assignment in the current year, or exam-approval authority for school-wide access. The combined affected suites passed 167 tests. Other analytics routes and browser acceptance remain to be reviewed. |
| Exam publication | Existing publication changes require the exam approval permission. Published-result corrections and snapshots need an agreed policy. |
| Admission and homework uploads | Private roots and permission-checked downloads exist. Retention policy, malware scanning and a real-data recovery drill remain open. |
| Finance integrity | API, admin and direct model deletion check receipt dependencies; queryset bulk deletion and hard deletion are disabled. Ordinary model and queryset changes to receipt financial fields and deletion state are guarded. Billing, currency and legacy tests passed 361; focused receipt tests passed 29. Raw SQL and deliberate low-level bypasses remain possible; audited receipt corrections, ledger reversals and reconciliation remain open. |
| Paynow | Checkout, callbacks and settlement are disabled by default; mocked tests are not provider or financial acceptance. |
| External assistant | Optional provider is disabled by default. Approved account, data handling and wider testing remain open. |

The prior automatic approval review rejected starting an isolated frontend for
the nurse browser test with the reason "blocked by policy". That browser
journey remains unverified; do not bypass the rejection.
