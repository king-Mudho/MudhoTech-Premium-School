# Blockers

| ID | Blocker | Impact | Needs |
|---|---|---|---|
| B-01 | No server-side PDF engine (Cairo, WeasyPrint or headless Chrome) is installed or approved | Downloadable PDF and batch PDF export are not built; printing uses the browser at true size | A decision on the PDF engine and its deployment dependency |
| B-02 | Physical print and QR scan calibration cannot be done from this environment | AC-10 is open; duplex alignment is untested | Print one certificate and one card sheet on the school's printer; scan the QR codes with a phone |
| B-03 | `PUBLIC_SITE_URL` production value unknown | QR codes would point at localhost | Set `PUBLIC_SITE_URL` in the production environment before real issuing |
| B-04 | RESOLVED 2026-12-03: dynamic report-card renderer built (ADR-007), using the default grade scale | — | Grading scales per level still to confirm with the school |
| B-05 | "Remember me" on sign-in has no backend support | The sign-in page has no remember-me option | A session-length policy decision |
| B-06 | RESOLVED 2026-12-03: picker, preview, issue and print regions checked in the browser | — | — |
| B-07 | School phone, email and website are empty in school settings | The card back prints an empty "Contact:" line | Fill in the school contact details in settings |
| B-08 | Guardian and learner portal access to published report cards is not decided | Published reports are visible only to staff | A decision on portal release (and any fee-clearance rule) |
| B-09 | The annual report weights terms equally (BR-EXM-016) as an assumption | Annual scores may not match the school's policy | Confirm the annual weighting with the school |
| B-10 | Whether class teachers may write their own comments is not decided | Teachers can view and print only; comments are entered by staff with `change` rights | A decision on the comment workflow (and any review step before publishing) |
| B-12 | The 3 mm card safe margin and 12 mm minimum card QR size are working assumptions, not measured on the school's card printer | Card layouts are checked against these values; a printer with a wider unprintable edge or poorer resolution could clip or blur items that pass | A test print on the school's card printer (or the printer's specification) to confirm or adjust `CARD_SAFE_MARGIN_MM` and `CARD_MIN_QR_MM` |
| B-13 | Whether a teacher should see only their own classes' discipline records is not decided | Today a teacher sees every incident and any learner's full behaviour record; "my classes" is an optional filter | A decision on teacher scope for discipline (and whether class teachers of other years keep access to past records) |
| B-14 | Whether roles with read access to staff (Librarian, School Nurse) should see staff personal details and documents is not decided | They can read every staff member's date of birth, marital status, addresses, emergency contact and uploaded documents, though they need only names and contact details to look people up | A decision on what read access to staff covers (a narrower view, or documents and personal fields kept to HR) |
| B-11 | A school with one administrator cannot approve its own new designs (BR-CRT-021 forbids self-approval, with no exception) | New certificate and ID-card designs stay in review until a second person with `approve` reviews them | A decision on whether a single-administrator school may self-approve (and if so, how it is recorded) |
