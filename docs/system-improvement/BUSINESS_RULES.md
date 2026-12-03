# Business rules added or changed

Rules are also documented where they are enforced, in
`backend/apps/certificates/services/issuing_service.py`,
`backend/apps/certificates/services/layout_service.py` and
`backend/apps/examinations/services/report_card_service.py`.

| Rule | Statement | Enforced in | Tested in |
|---|---|---|---|
| BR-CRT-007 | A designed document freezes its finished artwork and its SHA-256 at issue. Later template or artwork changes cannot restyle it. | `issue_certificate`, `issue_id_card` | `test_designs.py::test_a_designed_certificate_freezes_its_artwork` |
| BR-CRT-008 | Every issued document has an opaque 16-character random token (96 bits). The public check reveals only status, type, title, serial, dates, school and the holder's initials. | `IssuedDocument.verification_token`, `public_verification`, `VerifyDocumentView` | `test_verification_*` |
| BR-CRT-009 | A repeated issue request with the same request key returns the document already issued; it never issues a second one. That includes concurrent duplicates. | `_create_once` (unique `request_key`) | `test_a_repeated_request_issues_once` |
| BR-CRT-010 | Documents are issued only to active learners and active staff. | `_require_active` | `test_a_withdrawn_learner_cannot_be_issued_documents` |
| BR-CRT-011 | A designed ID card never carries address, phone, date of birth, blood group or guardian details, whatever the template's field list says. | `ID_CARD_PRIVATE_FIELDS` in `issue_id_card` | `test_a_designed_card_never_prints_private_details` |
| BR-CRT-012 | An ID-card design is made for learners or for staff; a template cannot use a design for the other audience. | `save_id_card_template` | `test_a_staff_design_cannot_be_used_for_learner_cards` |
| BR-CRT-013 | A template-editor layout is stored only as validated, bounded element data (text, logo, verification code, line, box) in millimetres, never as markup. Every save is a new numbered version; versions are never edited, and restoring an old one writes a new version. | `layouts.validate_layout`, `layout_service.save_version`, `CertificateLayoutVersion.save` | `test_validation_*`, `test_saving_writes_numbered_versions_and_never_edits_one` |
| BR-CRT-014 | A template uses one exact layout version. Editing the layout does not restyle the template until it is moved to the newer version. | `CertificateTemplate.layout_version` | `test_a_template_stays_on_its_version_until_moved` |
| BR-CRT-015 | A template may only use a layout version whose sample draws without problems (text that cannot fit at its smallest size, essential items outside the 10 mm safe area). Issuing refuses a certificate whose real values cause a problem. | `layout_service.require_usable`, `render_for_template` | `test_a_template_cannot_use_a_version_with_problems_or_both_kinds`, `test_a_real_name_that_cannot_fit_refuses_to_issue` |
| BR-CRT-016 | A layout cannot be deleted while a template uses any of its versions; archive it instead. | `layout_service.delete_layout` | `test_a_layout_in_use_cannot_be_deleted` |
| BR-CRT-017 | Logo and signature uploads are PNG or JPEG only, at most 2 MB, 4000 px a side and 12 MP, and at least 120 px across. They are decoded and re-encoded as a fresh PNG, which drops metadata and anything that is not pixels. Signatures have their white paper made transparent and their margins trimmed. The logo can be set only through the checked upload, never through the profile update. | `certificates.branding.clean_image`, `SchoolLogoView`, `signatory_service.create/update` | `test_uploads_are_reencoded_without_metadata`, `test_non_images_are_refused`, `test_size_limits_are_enforced`, `test_signature_white_becomes_transparent_and_margins_are_trimmed`, `test_school_logo_upload_is_sanitised_and_raw_logo_writes_are_ignored` |
| BR-CRT-018 | A signature element names one signatory. A withdrawn (inactive) or deleted signatory is an error: no template can take that layout version and nothing is issued from it. Documents already issued keep the signature they were drawn with. A signature that would print below 150 dpi is a warning. | `layouts.validate_layout`, `layouts.render.draw`, `layout_service.active_signatures` | `test_signature_elements_must_name_a_signatory`, `test_a_withdrawn_signatory_blocks_new_use_and_issuing`, `test_a_low_resolution_signature_is_warned_about` |
| BR-CRT-019 | A signatory used by any layout version cannot be deleted; withdraw them instead. | `signatory_service.delete` | `test_a_signatory_used_by_a_layout_cannot_be_deleted` |
| BR-EXM-010 | Report cards draw only on published exams. | `report_card_service._check_exam` | `test_an_unpublished_exam_cannot_be_reported` |
| BR-EXM-011 | Publishing freezes the computed values, the comments, the drawn pages and their SHA-256. Later mark changes cannot alter a published report. | `report_card_service.publish` | `test_publishing_freezes_values_and_pages` |
| BR-EXM-012 | A published report is never edited. A correction is a new draft version with a reason; when it is published, the earlier version is marked superseded and kept. | `start_correction`, `publish` | `test_a_correction_supersedes_only_when_published` |
| BR-EXM-013 | At most one draft and one published report per learner and exam (term) or per learner and year (annual). Preparing again returns the existing draft. | DB constraints `uniq_term_report_per_status`, `uniq_annual_report_per_status`; `prepare` | `test_preparing_again_returns_the_same_draft_and_refuses_after_publication` |
| BR-EXM-014 | Absent, not-recorded and pending marks are shown as such and never counted as zero; a real zero is counted. | `build_snapshot` | `test_absent_missing_and_pending_are_shown_not_counted_as_zero`, `test_a_real_zero_is_counted` |
| BR-EXM-015 | Term score = marks obtained / full marks, over the papers that have a mark, each paper out of its own full mark. Rounded to 0.1, half up. | `build_snapshot` | `test_term_scores_use_each_papers_own_full_mark` |
| BR-EXM-016 | Annual reports take exactly one published exam per term of one year. Terms are weighted equally; a term without results is skipped. **The equal weighting is a working assumption awaiting the school's confirmation (B-09).** | `_ordered_annual_exams`, `build_snapshot` | `test_annual_weights_terms_equally_and_skips_terms_without_results`, `test_annual_needs_one_published_exam_per_term` |

## Unchanged by decision
Plain (design-less) ID-card templates still print the fields the school chose, including
date of birth and blood group. Existing tests assert that behaviour, and changing it would
change a requirement the school set. See ADR-004.
