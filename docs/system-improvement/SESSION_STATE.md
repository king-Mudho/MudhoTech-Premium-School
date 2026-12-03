# Session state

Last updated: 2026-12-03. Branch `feat/school-pulse-shell-portal`. Tranche 1 is committed (4ac9c52) and pushed. Report cards (T-RC-01) are **uncommitted**.

## Where things stand
- Tranche 1 (design pack: certificates and ID cards, with verification) is implemented. The backend is tested; the frontend passes type-check and lint.
- The dev database is migrated (`certificates.0003`, `schoolsettings.0002`). Its one existing document got its own token.
- `/verify/<token>` was checked in the browser against a real dev document ("Genuine and current", initials only) and an unknown code ("No matching document").

## Exact next actions
1. Done 2026-12-03: browser checks of the picker, preview, issue and print regions. The dev database now holds two TEST templates plus CERT000002 and IDC000001 (issued to ADM00001). On 2026-12-03 the user decided to keep them as they are, so do not revoke or deactivate them.
2. Fill in the school phone, email or website in settings (B-07).
3. Set `PUBLIC_SITE_URL` for any shared or staging environment. (B-03)
4. Print one certificate and one card sheet on the school printer; scan the QR codes. (B-02)
5. Report cards (T-RC-01) are built and browser-checked on 2026-12-03. Migration `examinations.0002_reportcard` is applied to the dev database. Eight TEST drafts exist for Form 1 A from "Mid-Term Test - Term 1" (Tapiwa Moyo's has a test teacher comment). None has been published. They are drafts, so they can be deleted from the publish page.
6. Open decisions for report cards: B-08 (portal release), B-09 (annual weighting), B-10 (teacher comments).
7. Next tranche: T-CRT-13 (logo and signature images), then T-CRT-14 (template lifecycle).

## Environment notes
- Backend tests: `backend/.venv/Scripts/python.exe -m pytest` (no xdist installed). Do not run two suites at once: they share the `test_mudhotech_school` database.
- If `next dev` serves 404 for every route, stop it and delete `frontend/.next/dev` (a generated cache).
- `zxing-cpp` is needed only by the QR decoding tests (development requirements).
