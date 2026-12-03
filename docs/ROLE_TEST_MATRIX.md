# Role and module test matrix

This is a work tracker, not approval for production. Tests use synthetic data.
The seeded roles can be customised by a school, so a school's final access
review must also cover its actual accounts, links and role grants.

| Role | Login, four module access boundaries, logout (API) | Browser workflow status |
| --- | --- | --- |
| Administrator | Covered | Portal, report-card selection and receipt register checked; full workflows pending |
| Teacher | Covered | Portal and one homework review checked; medical-alert scope checked through API tests; full workflows pending |
| Cashier | Covered | Synthetic browser payment and persistent invoice balance checked; further cases pending |
| Accountant | Covered | Payment review API journey checked; complete browser journey pending |
| Librarian | Covered | Synthetic browser book creation, learner membership, issue, return and loss checked; staff membership and other failure cases pending |
| School nurse | Covered | Learner search, medical edit validation and clinical-read auditing checked through focused API tests; complete browser journey pending |
| HR officer | Covered | Synthetic leave-type creation, request, approval and search checked; individual entitlements implemented and API/concurrency tested, with browser verification and further cases pending |
| Learner | Covered | Portal and one homework submission checked; full workflows pending |
| Guardian | Covered | Portal, timetable, homework history, report card and statement checked; additional workflows pending |

The API smoke test exercises the billing-invoice, library-book, medical-record
and payroll-run endpoints for each role, checking both granted and denied access.
It does not prove the safety of every object or action. Existing module API and
service tests provide additional coverage; `TESTING_PROGRESS.md` records their
results and known gaps. A superuser uses a separate account flag and still needs
an end-to-end browser pass.

The following need separate, realistic end-to-end journeys, including negative
permission checks, error recovery, reloads and verification of persisted data:
admissions and guardian links; academic setup, attendance and examinations;
fees, credits, allocations and ledger reconciliation; staff, payroll and
leave; library; inventory and uniforms; transport, dormitories and sport;
medical and discipline; messaging and downloads; website and helpdesk; reports,
backups and restore. Printed documents also need print-preview and physical
output checks, and Paynow/EcoCash needs a provider sandbox journey.
