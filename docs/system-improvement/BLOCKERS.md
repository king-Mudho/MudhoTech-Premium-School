# Blockers

| ID | Blocker | Impact | Needs |
|---|---|---|---|
| B-01 | No server-side PDF engine (Cairo, WeasyPrint or headless Chrome) is installed or approved | Downloadable PDF and batch PDF export are not built; printing uses the browser at true size | A decision on the PDF engine and its deployment dependency |
| B-02 | Physical print and QR scan calibration cannot be done from this environment | AC-10 is open; duplex alignment is untested | Print one certificate and one card sheet on the school's printer; scan the QR codes with a phone |
| B-03 | `PUBLIC_SITE_URL` production value unknown | QR codes would point at localhost | Set `PUBLIC_SITE_URL` in the production environment before real issuing |
| B-04 | Report-card templates need a dynamic results renderer and an agreed data mapping from examinations | Report-card integration not started | Confirm grading scales and comment rules per level |
| B-05 | "Remember me" on sign-in has no backend support | The sign-in page has no remember-me option | A session-length policy decision |
| B-06 | RESOLVED 2026-12-03: picker, preview, issue and print regions checked in the browser | — | — |
| B-07 | School phone, email and website are empty in school settings | The card back prints an empty "Contact:" line | Fill in the school contact details in settings |
