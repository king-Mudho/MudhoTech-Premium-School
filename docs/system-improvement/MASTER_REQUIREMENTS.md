# Master requirements

Source: the "Master autonomous execution prompt" given on 2026-12-03, together with
`School Certificate Design Standards Pack/DESIGN-STANDARDS.md`.

The prompt covers a whole-system programme. This repository works through it in
tranches, recorded in `IMPLEMENTATION_TRACKER.md` and `tasks.json`.

## Programme goals (from the prompt)
| ID | Goal |
|---|---|
| MR-01 | Audit the whole repository and keep a persistent record of what exists and what is missing. |
| MR-02 | Turn the design pack into working, database-driven templates for certificates, student and staff ID cards, and report cards. |
| MR-03 | Rebuild business logic across the school's modules where it is wrong or missing. |
| MR-04 | Provide one document studio and a template editor. |
| MR-05 | Meet security, performance, testing (unit, API, integration, E2E, rendering) and documentation standards. |
| MR-06 | Keep tracker files current so work can resume after any interruption. |

## Hard constraints (quoted from the prompt)
- Never bypass security controls or permission prompts.
- No unauthorised production deployment, destructive database operations, external messages or real financial transactions.
- Use isolated development and test environments with synthetic data. Do not reset databases to fix migrations.
- Do not overwrite unrelated user changes, and do not delete working functionality because it is hard to follow.
- Do not copy the pack's fictional names, marks, signatures or placeholder QR codes into real records.
- Do not invent research findings or legal requirements.
- Do not weaken valid tests to make the suite pass.
- Keep a learner's home address, sensitive identity details, medical information and unnecessary guardian information off cards.
- Do not claim production readiness while deployment dependencies remain unverified.

## Design-standard acceptance criteria (DESIGN-STANDARDS.md, "Acceptance criteria")
AC-01 to AC-12 are traced in `REQUIREMENTS_TRACEABILITY.md`.
