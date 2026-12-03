# Business rules added or changed

Rules are also documented where they are enforced, in
`backend/apps/certificates/services/issuing_service.py`.

| Rule | Statement | Enforced in | Tested in |
|---|---|---|---|
| BR-CRT-007 | A designed document freezes its finished artwork and its SHA-256 at issue. Later template or artwork changes cannot restyle it. | `issue_certificate`, `issue_id_card` | `test_designs.py::test_a_designed_certificate_freezes_its_artwork` |
| BR-CRT-008 | Every issued document has an opaque 16-character random token (96 bits). The public check reveals only status, type, title, serial, dates, school and the holder's initials. | `IssuedDocument.verification_token`, `public_verification`, `VerifyDocumentView` | `test_verification_*` |
| BR-CRT-009 | A repeated issue request with the same request key returns the document already issued; it never issues a second one. That includes concurrent duplicates. | `_create_once` (unique `request_key`) | `test_a_repeated_request_issues_once` |
| BR-CRT-010 | Documents are issued only to active learners and active staff. | `_require_active` | `test_a_withdrawn_learner_cannot_be_issued_documents` |
| BR-CRT-011 | A designed ID card never carries address, phone, date of birth, blood group or guardian details, whatever the template's field list says. | `ID_CARD_PRIVATE_FIELDS` in `issue_id_card` | `test_a_designed_card_never_prints_private_details` |
| BR-CRT-012 | An ID-card design is made for learners or for staff; a template cannot use a design for the other audience. | `save_id_card_template` | `test_a_staff_design_cannot_be_used_for_learner_cards` |

## Unchanged by decision
Plain (design-less) ID-card templates still print the fields the school chose, including
date of birth and blood group. Existing tests assert that behaviour, and changing it would
change a requirement the school set. See ADR-004.
