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
| BR-CRT-020 | A certificate or ID-card design is a draft, in review or approved. Only an approved, active design issues documents (single and batch); new designs start as drafts. Designs that existed before review began were marked approved by migration `certificates.0008`. | `template_lifecycle.require_issuable`, `issue_certificate`, `issue_id_card`, `issue_batch` | `test_a_new_design_is_a_draft_and_cannot_issue`, `test_a_card_design_also_needs_approval`, `test_the_full_review_path_then_issues`, `test_the_upgrade_marks_existing_designs_approved` |
| BR-CRT-021 | Approving needs `approve` on the design module, and the approver cannot be anyone who wrote or submitted the version under review. Returning for changes needs `approve` and a reason. | `template_lifecycle.approve`, `return_for_changes`; `TemplateReviewMixin` | `test_nobody_approves_a_version_they_wrote_or_submitted`, `test_returning_needs_a_reason_and_goes_back_to_draft`, `test_approving_needs_the_approve_right` |
| BR-CRT-022 | Changing anything that prints on an in-review or approved design sends it back to draft and records which fields changed; renaming does not. Status and retirement cannot be set through the ordinary save. | `template_lifecycle.after_save`, `printing_changes`; `save_certificate_template`, `save_id_card_template` | `test_changing_what_prints_sends_an_approved_design_back_to_draft`, `test_a_design_under_review_returns_to_draft_when_edited`, `test_status_cannot_be_set_through_the_save_service_or_api` |
| BR-CRT-023 | Retiring stops a design issuing without touching documents already issued; reinstating restores it under its existing approval. A design in review must be withdrawn before it can be retired. | `template_lifecycle.retire`, `reinstate` | `test_retiring_stops_issuing_but_keeps_issued_documents`, `test_a_design_in_review_cannot_be_retired` |
| BR-CRT-024 | An ID-card layout is CR80 (85.6 × 53.98 mm, landscape or portrait) with a front and a back, each checked the same way as a certificate page: text must fit, essential items stay inside a 3 mm safe margin, and the verification code is at least 12 mm. Element ids are unique, and there is at most one code and one photo, across both sides. A layout's kind never changes; certificate templates take only certificate layouts and card templates only card layouts. | `layouts.validate_layout`, `layout_service.save_version`, `require_usable`, `save_certificate_template`, `save_id_card_template` | `test_card_pages_are_cr80_in_both_orientations`, `test_every_card_start_draws_both_sides_cleanly`, `test_one_photo_one_code_and_unique_ids_across_both_sides`, `test_card_code_size_and_safe_margin`, `test_a_card_layout_stays_a_card`, `test_templates_take_only_their_own_kind_of_layout` |
| BR-CRT-025 | A card layout can print only the card fields offered by the editor (name, class or role, ID number, card number, dates, card title and school details). Home address, birth date, medical and guardian details are not available to it, and issuing strips them as for designed cards. | `layouts.CARD_FIELDS`, `issuing_service.card_layout_values`, `issue_id_card` | `test_private_details_cannot_be_printed_on_a_card`, `test_a_layout_card_never_carries_private_details` |
| BR-CRT-026 | A card issued to someone with no photo on file still issues, printing an outline where the photo goes, and the issuer is warned: the Issue page previews any card (layout, pack or plain) for the chosen cardholder before issuing and lists such warnings in plain words. A name or value that cannot fit refuses to issue rather than printing clipped. | `layouts.render.draw`, `layout_service.render_card_for_template`, `issuing_service.preview_id_card`, `POST /certificates/issued/preview-card/` | `test_a_card_without_a_photo_still_issues_with_a_warning`, `test_the_issuer_previews_a_layout_card_and_is_told_about_a_missing_photo`, `test_a_preview_with_a_photo_has_no_photo_warning`, `test_pack_and_plain_cards_preview_too`, `test_a_name_that_cannot_fit_refuses_to_issue`, `test_issuing_a_card_from_a_layout` |
| BR-CRT-027 | A layout text whose field has no value is drawn without it, never with a placeholder, and the editor, the preview and the issuer are each told in plain words (for example "the school phone, email and website are empty, so it prints as “Contact:”. Fill them in under school settings."). Issuing returns these notes with the new document, and a batch lists, per learner, the documents issued that are worth a look; nothing about them is stored. | `layouts.render._empty_fields`, `issuing_service._with_notes`, `issue_batch` | `test_an_empty_field_is_explained_not_printed_silently`, `test_empty_field_names_a_missing_class`, `test_issuing_returns_what_to_check`, `test_a_batch_lists_the_cards_that_need_a_look` |
| BR-CRT-019 | A signatory used by any layout version cannot be deleted; withdraw them instead. | `signatory_service.delete` | `test_a_signatory_used_by_a_layout_cannot_be_deleted` |
| BR-EXM-010 | Report cards draw only on published exams. | `report_card_service._check_exam` | `test_an_unpublished_exam_cannot_be_reported` |
| BR-EXM-011 | Publishing freezes the computed values, the comments, the drawn pages and their SHA-256. Later mark changes cannot alter a published report. | `report_card_service.publish` | `test_publishing_freezes_values_and_pages` |
| BR-EXM-012 | A published report is never edited. A correction is a new draft version with a reason; when it is published, the earlier version is marked superseded and kept. | `start_correction`, `publish` | `test_a_correction_supersedes_only_when_published` |
| BR-EXM-013 | At most one draft and one published report per learner and exam (term) or per learner and year (annual). Preparing again returns the existing draft. | DB constraints `uniq_term_report_per_status`, `uniq_annual_report_per_status`; `prepare` | `test_preparing_again_returns_the_same_draft_and_refuses_after_publication` |
| BR-EXM-014 | Absent, not-recorded and pending marks are shown as such and never counted as zero; a real zero is counted. | `build_snapshot` | `test_absent_missing_and_pending_are_shown_not_counted_as_zero`, `test_a_real_zero_is_counted` |
| BR-EXM-015 | Term score = marks obtained / full marks, over the papers that have a mark, each paper out of its own full mark. Rounded to 0.1, half up. | `build_snapshot` | `test_term_scores_use_each_papers_own_full_mark` |
| BR-EXM-016 | Annual reports take exactly one published exam per term of one year. Terms are weighted equally; a term without results is skipped. **The equal weighting is a working assumption awaiting the school's confirmation (B-09).** | `_ordered_annual_exams`, `build_snapshot` | `test_annual_weights_terms_equally_and_skips_terms_without_results`, `test_annual_needs_one_published_exam_per_term` |

## Unchanged by decision
## Billing rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-BIL-022 | A discount cannot take an invoice's total below what has already been paid on it. The allocation is reduced first, so the money stays on the learner's account as credit. A discount may use up exactly the outstanding balance. The discount is worked out from the invoice as saved (locked), not from the caller's copy. | `invoicing_service.apply_discount` | `test_a_discount_cannot_take_an_invoice_below_what_has_been_paid`, `test_a_discount_may_use_up_exactly_the_outstanding_balance`, `test_a_discount_uses_the_invoice_as_saved_not_a_stale_copy` |
| BR-BIL-023 | Cancelling an invoice reverses every ledger entry it posted (the invoice, added charges, discounts), dated the day of cancellation, so the receivable control drops to what learners still owe. Nothing is deleted. If the ledger refuses (for example a closed period), the invoice is not cancelled. Cancelling locks the invoice, so money cannot be allocated to it at the same moment; cancelling twice does nothing the second time. | `invoicing_service.cancel_invoice`, `billing_posting_service.reverse_invoice` | `test_cancelling_a_posted_invoice_reverses_its_entries`, `test_cancelling_an_unposted_invoice_needs_no_ledger`, `test_cancelling_and_allocating_at_once_never_leaves_money_on_a_cancelled_invoice` |

| BR-BIL-024 | An online (PayNow) attempt ends when the provider sends a signed "Cancelled" or "Failed" status before any money is confirmed: it becomes "failed" (shown to the guardian as "Not paid: cancelled or declined"), and a new payment for the learner can start. A signed paid status arriving after that is never posted automatically: it is held for finance review. An attempt still awaiting an outcome 30 minutes after it was sent appears in the PayNow review queue, because it blocks the learner's next online payment. | `paynow_reconciliation.confirm_status`, `paynow_review.AWAITING_REVIEW_AFTER`, `guardian-payment-state.mjs` | `test_a_declined_prompt_closes_the_attempt_and_a_new_payment_can_start`, `test_a_cancelled_attempt_is_closed_and_a_later_paid_status_is_held_for_review`, `test_an_attempt_left_awaiting_with_no_outcome_is_listed_for_review`, node `a cancelled or declined payment…` |

## Finance rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-FIN-017 | Fiscal periods never overlap, so every date belongs to exactly one period. A closed period's dates cannot change (reopen it first), and a period cannot be shrunk so that any of its entries falls outside it. Posting, reversing and closing lock the period, so nothing posts into a period while it is being closed. | `FiscalPeriodSerializer.validate`, `posting_service.period_for(lock=…)`, `close_period` | `test_a_period_cannot_overlap_another`, `test_moving_a_period_onto_another_is_refused`, `test_a_closed_period_dates_cannot_change`, `test_a_period_cannot_shrink_away_from_its_entries`, `test_nothing_posts_into_a_period_while_it_is_being_closed` |
| BR-FIN-034 | In a bank reconciliation, a line cleared on an earlier statement of the same account counts as cleared; a line first cleared on a later statement was still outstanding at this one. | `reconciliation_service.summary` | `test_the_next_months_reconciliation_counts_last_months_cleared_lines_as_cleared`, `test_a_line_cleared_in_a_later_month_was_still_outstanding_earlier` |

## Payroll rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-PAY-009 (strengthened) | Approving, paying, generating and deleting payslips lock the run, so a run approved twice at once posts to the ledger once, and no payslip joins a run while it is being approved. | `payroll_service.approve_run`, `mark_paid`, `generate_payslip`, `delete_payslip` | `test_a_run_approved_twice_at_once_posts_once` |
| BR-PAY-011 | Unpaid leave is charged to the pay period its working days fall in. A request that crosses into the next period is split in proportion to its working days on each side; a half day stays a half day. | `payroll_service.unpaid_leave_days` | `test_unpaid_leave_across_two_pay_periods_is_split_between_them`, `test_a_half_day_inside_the_period_still_counts_as_a_half` |
| BR-PAY-012 | Nobody who left before a pay period starts is paid for it, and a whole-staff run does not list former staff as skipped. Leaving during the period is still paid; any pro-rating for joiners and leavers is a school policy decision not yet made. | `payroll_service.generate_payslip`, `generate_run` | `test_staff_who_left_before_the_period_are_not_paid`, `test_staff_who_leave_during_the_period_are_still_paid` |
| BR-PAY-013 | Pay runs never overlap, so no day is paid twice. | `payroll_service.create_run` | `test_pay_runs_cannot_overlap` |

## Accounts rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-AUTH-003 (strengthened) | Every failed sign-in is counted in the database itself, so wrong passwords tried in parallel, or from a stale copy of the account, are all counted and the lockout still applies at the threshold. | `User.register_failed_login` | `test_failed_logins_counted_from_stale_copies_are_not_lost`, `test_parallel_wrong_passwords_still_lock_the_account` |

## Analytics rules added with the breakdowns
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-BI-006 | A breakdown lists every active grade, or every active class of the chosen grade, including those with nothing recorded. | `breakdown_service.breakdown` | `test_enrolment_by_grade_lists_every_grade`, `test_class_level_lists_the_classes_of_one_grade` |
| BR-BI-007 | A rate with no denominator is empty in a breakdown, never 0%. | `breakdown_service._attendance`, `_results` | `test_attendance_rate_per_grade_and_none_without_registers` |
| BR-BI-008 | Each measure is gated by its own module's permission, as its headline figure is; the BI grant alone breaks nothing down. | `breakdown_service.available_to` | `test_the_bi_grant_alone_breaks_nothing_down` |
| BR-BI-001 (strengthened) | Outstanding fees are billed less paid, each summed on its own, so an invoice counts once however many payments it has. | `kpi_service._billing_kpis`, `breakdown_service._fees` | `test_outstanding_counts_an_invoice_once_however_many_payments`, `test_fees_by_class_count_each_invoice_once` |

## Examinations rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-EXM-011 | Learners on the same percentage share a class position, and the next position skips (1, 1, 3). | `marks_service.class_results` | `test_learners_with_the_same_percentage_share_a_position` |
| BR-EXM-012 | A percentage between whole-number bands gets the band it has reached (79.5 with B 70-79 and A 80-100 is a B). A gap of a whole mark or more is a mistake in the scale and gives no grade. | `marks_service.grade_for` | `test_a_percentage_between_whole_number_bands_gets_the_band_reached`, `test_a_real_gap_in_the_scale_still_gives_no_grade` |

## Fixed assets rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-FAS-018 | Impairment is a charge against the asset like depreciation: book value on the register, reducing-balance depreciation and disposal are all net of it, and disposal removes it from accumulated depreciation with the depreciation. | `asset_service.dispose_asset`, `register_report`; `depreciation_service.charge_for`, `preview_run` | `test_disposing_of_an_impaired_asset_counts_the_impairment`, `test_the_register_shows_the_impaired_book_value`, `test_reducing_balance_runs_on_the_impaired_value` |
| BR-FAS-019 | A depreciation run is posted once and an asset disposed of once (both locked); a draft cannot be posted over days a posted run already covers, or once depreciation has posted since it was made. | `depreciation_service.post_run`; `asset_service.dispose_asset` | `test_a_run_is_posted_once`, `test_an_overlapping_draft_cannot_be_posted`, `test_an_asset_is_disposed_of_once` |
| BR-FAS-020 | A disposal cannot be dated before the end of depreciation already posted for the asset. | `asset_service.dispose_asset` | `test_a_disposal_is_not_dated_inside_posted_depreciation` |

## Uniforms rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-UNI-009 | A sale is completed once and voided once: both work from the sale as it stands, locked, so a second click or till changes nothing. | `pos_service.complete_sale`, `void_sale` | `test_a_sale_is_completed_once`, `test_a_sale_is_voided_once` |
| BR-UNI-004 (strengthened) | A sale cannot be dated in the future, and its lines are checked against the stock held on its own date (BR-INV-003); stock sold elsewhere in the meantime is a refusal, not a server error. | `start_sale`, `add_line`, `complete_sale` | `test_a_sale_is_dated_when_the_stock_was_there` |
| BR-UNI-007 (strengthened) | A statement from a date opens with what was owed before it, so its closing balance is what the learner owes. | `pos_service.statement`; the uniform accounts page and CSV | `test_a_statement_from_a_date_carries_what_was_owed` |

## Inventory rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-INV-003 (strengthened) | Stock cannot go negative on any date: an outbound movement is checked against the balance on its own date and every later day, so a backdated issue cannot take stock that had not yet arrived. | `stock_service.available_from`, `record_movement` | `test_stock_cannot_go_negative_on_any_date` |
| BR-INV-006 (strengthened) | A return works from the issue as it stands, locked, so two clicks or two clerks bring the stock back once. | `stock_service.return_item` | `test_a_stale_return_cannot_bring_stock_back_twice` |
| BR-INV-008 | A stock movement cannot be dated in the future. | `record_movement` | `test_a_movement_cannot_be_dated_in_the_future` |
| BR-INV-009 | Stock is issued only to current staff, and received only into open stores; a closed store can still be emptied and take back returns. | `issue_item`, `record_movement` | `test_stock_goes_only_to_current_staff_and_open_stores` |
| BR-INV-010 | A store or category with stock history cannot be deleted; the refusal (409) says what uses it. | `InUseOnDelete` in `inventory/views.py` | `test_a_store_or_category_in_use_cannot_be_deleted` |

## School settings rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-SYS-002 | An academic year, term or currency that any record uses cannot be removed; the refusal (409) names what uses it. A year's unused terms go with it. | `settings_service.delete_academic_year`, `delete_academic_term`, `delete_currency` | `test_a_year_in_use_cannot_be_deleted`, `test_a_currency_in_use_cannot_be_deleted` |
| BR-SYS-003 | Editing a year's dates cannot leave any of its terms outside it. | `AcademicYear.clean` | `test_a_year_cannot_shrink_past_its_terms` |
| BR-SYS-004 | The current term always belongs to the current year: making a term current makes its year current, and making a year current clears a current term from another year. `is_current` changes only through set-current. | `settings_service.set_current_year`, `set_current_term`; serializers | `test_the_current_term_belongs_to_the_current_year` |
| BR-BIL-002 (strengthened) | A document number counter can be moved forward but never back. | `NumberSequenceSerializer.validate_next_value` | `test_a_number_sequence_cannot_be_wound_back` |
| BR-EXAM-001 (strengthened) | Grade bands lie between 0 and 100 per cent. | `GradeBand.clean` | `test_grade_bands_are_percentages` |

## Academics rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-ACAD-011 (strengthened) | A class-section that anything points at (enrolments, exams, homework, attendance, downloads and every other record, not only allocations and class teachers) cannot be removed, directly or by narrowing a class level's sections. The refusal is a 409 naming what holds it. | `structure_service._assert_class_section_unused`; `ClassLevelViewSet.update` | `test_a_class_with_learners_cannot_be_removed` |
| BR-ACAD-002 (strengthened) | A class level edit is all or nothing: if its sections cannot be changed, its name and order are not changed either. | `ClassLevelViewSet.update`; `delete_class_level` | `test_a_refused_class_level_edit_changes_nothing` |
| BR-ACAD-013 (strengthened) | Changing an allocation's teacher, class or subject keeps the timetable rules: it is refused if its lessons would put a teacher in two places at once. | `SubjectAllocationViewSet.update` | `test_reassigning_an_allocation_cannot_double_book_a_teacher` |
| BR-ACAD-009 (strengthened) | "My classes" means this year's classes, unless a year is named. This applies wherever "mine" is used (academics, medical, dormitory, sport, transport). | `structure_service.own_class_sections` | `test_my_classes_are_this_years_classes` |

## Homework rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-HW-007 | A teacher sets, edits, deletes and marks homework only for a class and subject they are allocated that year. `approve` on homework evaluation covers any class; roles with full rights on it hold it (migration `homework.0003`). | `homework_service.may_manage`; `HomeworkViewSet` | `test_a_teacher_sets_and_marks_only_their_own_classes`, `test_teacher_can_assign_and_evaluate` |
| BR-HW-008 | Reviewing submissions follows BR-HW-007, so an administrator can review any class's. | `submission_views._teacher_can_review` | `test_an_administrator_can_review_submissions`, `test_homework_submission_and_teacher_review_are_scoped` |
| BR-HW-006 (strengthened) | An edit that moves homework must land on an allocated subject, and marked or submitted homework cannot move to another class or year. | `homework_service.check_edit` | `test_marked_homework_cannot_move_class` |
| BR-HW-005 (strengthened) | A withdrawn learner is not marked, as they are not on the sheet. | `record_evaluations` | `test_a_withdrawn_learner_is_not_marked` |

## Messaging rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-MSG-009 | A class audience (a class's learners or guardians) means the class in the current academic year, for messages and for who sees a notice. | `audience_service._learners`, `_guardians`; `announcement_service._audience_filter` | `test_a_class_audience_is_this_years_class` |
| BR-MSG-010 | A notice is edited, taken down or its readership read only by whoever posted it or someone who runs the board; an edit keeps the posting rules (a title and body, not ending before it starts). | `announcement_service.may_manage`, `check_edit`; `AnnouncementViewSet` | `test_a_teacher_manages_only_their_own_notices`, `test_editing_a_notice_keeps_the_rules_of_posting` |
| BR-MSG-007 (strengthened) | A queued campaign is claimed by exactly one worker before anything is sent. | `campaign_service.deliver` | `test_a_campaign_is_delivered_by_one_worker_only` |

## Staff rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-STF-007 | Giving a staff member roles, on the staff screen or while onboarding, needs `change` on account administration (`administration.user`) and is recorded in the audit log; the staff grant alone does not allow it. | `StaffViewSet.set_roles`, `create`; `staff_service.may_grant_roles` | `test_hr_cannot_hand_out_roles` |
| BR-STF-006 (strengthened) | Removing a staff record also marks them left and closes their login; only set-active changes whether someone is serving, it reads "false" as false, refuses a malformed or pre-joining leaving date, is audited, and nobody switches off their own login. | `staff_service.set_staff_active`, `remove_staff`; `SetActiveSerializer` | `test_deleting_a_staff_member_closes_their_login`, `test_an_edit_cannot_switch_a_staff_member_off`, `test_set_active_reads_its_input_and_is_audited` |

## Discipline rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-DIS-007 | Only an open incident can be edited. An edit keeps the rules of logging: no future date, not dated after its own actions or guardian notice, no retired incident type, no blank description. | `discipline_service.check_edit`, `IncidentViewSet.update` | `test_a_closed_incident_cannot_be_edited`, `test_an_edit_keeps_the_rules_of_logging` |
| BR-DIS-008 | No action, resolution or guardian notice is dated in the future. | `discipline_service._not_in_the_future` | `test_no_step_is_dated_in_the_future` |
| BR-DIS-005 (strengthened) | "My classes" means the class-sections a user taught or was class teacher of in the incident's own academic year. | `discipline_service.own_classes`, `in_classes` | `test_mine_means_the_classes_taught_in_that_year` |

## Attendance rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-ATT-008 | A teacher opens, saves or marks a holiday on the register only for a class they teach this year (class teacher, or a current subject allocation). Covering another class needs `approve` on learner attendance, which roles with full rights on it hold. | `attendance_service.may_take_register`, `views._not_your_class`; migration `attendance.0002` | `test_a_teacher_cannot_take_another_classs_register`, `test_a_subject_teacher_may_take_the_register`, `test_teacher_can_take_a_register` |
| BR-ATT-003 (strengthened) | Only learners still on the roll can be marked: a withdrawn learner's old enrolment is refused, and is left out of a class holiday. | `mark_learner_register`, `mark_class_holiday` | `test_a_withdrawn_learner_cannot_be_marked` |
| BR-ATT-005 (strengthened) | The daily class report counts holiday marks on their own, never as present, and its rate leaves them out. | `class_attendance_summary`; report page | `test_the_daily_report_does_not_count_a_holiday_as_present` |

## Medical rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-MED-007 | Staff alert lists show learners on roll now: filtering by class means this year's class, and a learner who has left drops off the list while their alerts are kept. | `medical_service.staff_alerts`, `follow_ups_due` | `test_a_class_lists_only_this_years_learners`, `test_a_learner_who_has_left_is_not_on_the_staff_list` |
| BR-MED-003 (strengthened) | Editing a clinical record is logged as an access ("Edited a record"), because the response carries the whole record. | `MedicalRecordViewSet.perform_update` | `test_editing_a_record_logs_the_record_it_returns` |

## Learners rules added by the audit
| ID | Rule | Code | Tests |
|---|---|---|---|
| BR-LRN-016 | Promotion checks every class it would place a learner in before inserting anything. Where a learner's roll number is already taken in the target class (two classes merging), the learner is promoted without one and listed in `roll_numbers_cleared`. | `enrolment_service.promote` | `test_two_classes_merging_on_promotion_keep_every_learner`, `test_promotion_into_a_class_that_does_not_exist_is_refused` |
| BR-LRN-017 | A transfer refuses a roll number already used in the new class that year. | `enrolment_service.transfer` | `test_transfer_onto_a_taken_roll_number_is_refused` |
| BR-LRN-018 | Deleting a learner also withdraws them and disables their portal login. | `LearnerViewSet.destroy` | `test_deleting_a_learner_closes_their_portal_login` |

Plain (design-less) ID-card templates still print the fields the school chose, including
date of birth and blood group. Existing tests assert that behaviour, and changing it would
change a requirement the school set. See ADR-004.
