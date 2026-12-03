# System audit

Status: **partial**. This covers the certificates and ID-card area in depth and the
rest of the system only at inventory level. Each module's deeper audit is still a
task (ANALYSIS_REQUIRED) in `tasks.json`.

## Stack (verified)
- Backend: Django 5.2 + DRF, PostgreSQL (Docker, port 5433), Redis, Celery. Settings: `config.settings.{base,development,testing}`.
- Permissions: `HasModulePermission` with `permission_module` and `permission_action_map`; scoped throttles in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`.
- Frontend: Next.js 16.3 (Turbopack), React 19, Tailwind v4, TanStack Query. Session-cookie auth with CSRF.

## Certificates and ID cards: before this tranche
- Templates held text with `[token]` placeholders. Issuing recorded an `IssuedDocument` with a transactional serial (`numbering_service.allocate`, `select_for_update`) and frozen `rendered_body`.
- Printing was a plain HTML layout through the browser's print dialog; there was no true-size output.
- There was **no verification**: documents carried no code and could not be checked by a third party.
- Duplicate requests (for example a double-click or a network retry) issued a **second** document.
- Withdrawn learners and departed staff **could** be issued documents.
- An ID card printed whatever fields the template listed, including date of birth, address and blood group.
- The design pack was not used.

## Certificates and ID cards: after this tranche
See `IMPLEMENTATION_TRACKER.md` tranche 1.

## Known pre-existing test failures (baseline, 2026-12-03)
See `TEST_RESULTS.md`. None are in the certificates app.
