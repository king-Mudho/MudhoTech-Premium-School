# Module inventory

Backend apps in `backend/apps/` (33). Audit status shows how deeply each has been reviewed
under this programme. "Inventoried" means only that it was listed.

| App | Audit status | Notes |
|---|---|---|
| certificates | Audited, tranche 1 implemented | Design pack integration, verification, idempotency, eligibility, privacy |
| schoolsettings | Touched | `School.motto` added for certificate artwork |
| academics, accounts, analytics, attendance, billing, core, currency, discipline, dormitory, downloads, examinations, finance, fixedassets, fleet, helpdesk, homework, integration, inventory, learners, legacy, library, medical, messaging, partners, payroll, reporting, sport, staff, transport, uniforms, website | Inventoried | Deep audit pending (see tasks.json) |

Frontend route groups in `frontend/src/app/(app)/` mirror these modules. The public route
`/verify/[token]` was added outside the signed-in shell.
