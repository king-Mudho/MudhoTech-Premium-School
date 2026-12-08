# Implementation tracker

The machine-readable copy is `tasks.json`. Statuses follow the master prompt.

| ID | Task | Status | Tranche |
|---|---|---|---|
| T-CRT-01 | Integrate 12 certificate designs as database-selectable templates | VERIFIED | tranche-1 |
| T-CRT-02 | Integrate 4 ID card designs (front/back) with photo and QR | VERIFIED | tranche-1 |
| T-CRT-03 | Asset sanitiser for design SVGs | VERIFIED | tranche-1 |
| T-CRT-04 | Verification token, backfill migration, public verify endpoint and page | VERIFIED | tranche-1 |
| T-CRT-05 | Idempotent issuing via request_key | VERIFIED | tranche-1 |
| T-CRT-06 | Eligibility: active learners and staff only | VERIFIED | tranche-1 |
| T-CRT-07 | Keep private fields off designed ID cards | VERIFIED | tranche-1 |
| T-CRT-08 | Design catalogue and artwork endpoints | VERIFIED | tranche-1 |
| T-CRT-09 | Frontend design picker, artwork preview, true-size print, A4 card sheets with cut marks | VERIFIED | tranche-1 |
| T-CRT-10 | Visual check: picker, preview, issue, print regions | VERIFIED | tranche-1 |
| T-CRT-11 | Physical print and QR scan calibration | BLOCKED | tranche-1 |
| T-CRT-12 | Server-side PDF export and batch PDF jobs | BLOCKED | tranche-2 |
| T-CRT-13 | School logo and signature images on designs, with resolution warnings | DONE | tranche-2 |
| T-CRT-14 | Template lifecycle draft/review/approved/retired, kept separate from issuing | DONE | tranche-2 |
| T-RC-01 | Report-card dynamic renderer (primary/secondary, term/annual) with snapshots | VERIFIED | tranche-3 |
| T-ED-01 | Template editor (gallery, live preview, safe-area, structured elements) | IMPLEMENTED (certificates and ID-card front/back; card print margins unconfirmed, B-12) | tranche-4 |
| T-AUD-01 | Deep audit of each remaining module (31 apps) | IN_PROGRESS (billing, finance, payroll, accounts, learners, analytics, medical, examinations, attendance, discipline, staff, messaging, homework, academics, schoolsettings, inventory, uniforms and fixedassets audited, D-010 to D-074 fixed; the other 13 apps not yet) | tranche-5 |
| T-DEF-04 | Backup tests need a valid POSTGRES_CLIENT_BIN locally | VERIFIED | maintenance |
| T-DEF-05 | Helpdesk test uses a fixed date that has passed | VERIFIED | maintenance |

## Tranche 1 changes (uncommitted on `feat/school-pulse-shell-portal`)
Backend
- `apps/certificates/designs/`: the 12 + 8 pack SVGs, `__init__.py` (design registry) and `render.py` (sanitising loader, fitting text, QR, photo).
- `apps/certificates/models.py`: `design` and `design_title` on templates; `verification_token`, `rendered_svg`, `rendered_svg_back`, `artwork_sha256` and `request_key` on `IssuedDocument`; `ID_CARD_PRIVATE_FIELDS`.
- `apps/certificates/migrations/0003_*`: adds the fields and backfills a unique token for each existing document. `apps/schoolsettings/migrations/0002_school_motto.py`.
- `apps/certificates/services/issuing_service.py`: artwork rendering, idempotency, eligibility, privacy, audience check, samples and public verification.
- `apps/certificates/views.py`, `urls.py`, `serializers.py`: `catalogue/`, `issued/<id>/artwork/`, `verify/<token>/`, and preview SVG.
- `config/settings/base.py`: `PUBLIC_SITE_URL`, the `document_verify` throttle.
- `requirements/base.txt`: segno. `requirements/development.txt`: zxing-cpp (tests only).
- `apps/certificates/tests/test_designs.py`: 43 new tests.

Frontend
- `features/certificates/svg-image.tsx`, `design-picker.tsx`, `print-issued-document.tsx` (true-size print, `CardSheet`).
- `app/(app)/certificates/designs|issue|register`: picker, artwork preview, request keys, "Print card sheets".
- `app/verify/[token]/page.tsx`: public check.
- `app/globals.css`: named `@page` rules.
- `types/certificates.ts`, `services/certificates.ts`.
