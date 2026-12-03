# Requirements traceability (design-standard acceptance criteria)

| AC | Criterion (abridged) | Status | Evidence |
|---|---|---|---|
| AC-01 | All categories render on A4 at correct physical size | VERIFIED (certificates, ID cards); NOT STARTED (report cards) | `test_every_certificate_design_renders_both_ways`, `test_every_card_design_renders_front_and_back`; SVG width/height in mm |
| AC-02 | Long names, Unicode, missing fields, long wording fit without overlap | VERIFIED (shrink-to-fit, `text_too_long` refusal, `no_photo` warning) | `test_a_long_name_is_shrunk_not_cut`, `test_wording_that_cannot_fit_is_refused` |
| AC-03 | Logos keep aspect ratio; low-resolution warning | NOT STARTED | School logo upload is not yet placed on the designs |
| AC-04 | Preview and output match; font fallback controlled | IMPLEMENTED | Preview and issue share `render_certificate`; font fallback stacks in `render.py` |
| AC-05 | Samples marked; official issue needs authorisation | VERIFIED | Catalogue/preview marked SAMPLE; issue behind `certificates.issue.add` |
| AC-06 | Idempotent duplicates; unique concurrent serials | VERIFIED (idempotency); pre-existing (serial lock) | `test_a_repeated_request_issues_once` |
| AC-07 | Unauthorised users cannot edit/issue/view/revoke | VERIFIED for new endpoints | `test_catalogue_and_artwork_need_a_grant` + existing permission tests |
| AC-08 | QR verification handles issued, revoked, unknown without leaks | VERIFIED | `test_verification_*`; QR decoded with zxing-cpp |
| AC-09 | Mixed batch gives per-recipient result | PRE-EXISTING (`issue_batch`) | existing tests |
| AC-10 | Print samples reviewed at actual size on the intended printer | BLOCKED (B-02: needs physical printer) | |
| AC-11 | Issued artefacts immutable after template change | VERIFIED | `test_a_designed_certificate_freezes_its_artwork` |
| AC-12 | Audit history complete; accessibility and keyboard tested | PARTIAL | Picker is a keyboard-operable radiogroup; no audit-log or a11y test run yet |
