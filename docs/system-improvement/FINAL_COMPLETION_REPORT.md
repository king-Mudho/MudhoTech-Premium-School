# Completion report

**Status: the programme is NOT complete. This is not production-ready.** Tranche 1 of the
master prompt is done. The wider programme is still open: report cards, the template
editor, the deep module audit, PDF export and physical print checks. Those tasks are
listed in `tasks.json` with honest statuses.

## Tranche 1 delivered (2026-12-03)
- The design pack's 12 certificate and 4 ID-card designs are selectable on templates. They render with real data, escaped and fitted, and the finished artwork plus its SHA-256 is frozen at issue.
- Every document gets an unguessable verification code, printed as a scannable QR. A public `/verify/<code>` page shows only status, serial, dates, school and initials. It is rate-limited.
- Issuing is idempotent, refuses withdrawn learners and departed staff, and never puts private details on designed cards.
- Printing is at true size: A4 landscape certificates, and A4 sheets of 8 CR80 cards with cut marks and mirrored backs for duplex.
- There are 43 new backend tests. The full suite shows no regressions against the baseline.

## Before any real use
- Set `PUBLIC_SITE_URL` (B-03).
- Do a physical print and QR scan check (B-02).
- Do a signed-in visual check of the new screens (B-06).
