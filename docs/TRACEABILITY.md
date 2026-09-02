# Traceability

Legacy source → requirement → business rule → service → API → frontend → test.

One section per module, added as each module completes (Protocol Step 8).
Decision key: **Preserve** (match legacy) · **Improve** (legacy was wrong or
absent) · **Deprecate** (legacy behaviour deliberately not carried forward).

---

## Foundation (Phase 2)

```
mks/application/libraries/Auth.php
mks/application/controllers/Site.php
mks/application/models/Staff_model.php · User_model.php
  → FR-AUTH-001  Authenticate staff, learners and guardians
  → BR-AUTH-001..005
  → backend/apps/accounts/services/auth_service.py
  → POST /api/v1/auth/login|logout|password/change|password/reset
  → frontend/src/app/login/ · forgot-password/ · account/password/
  → apps/accounts/tests/test_auth.py  (13 tests)

mks/application/libraries/Rbac.php · config/mailsms.php
  → FR-AUTH-002  Role-based authorisation
  → Improve: per-module codes (legacy: 47 controllers borrowed `class`)
  → Improve: all roles resolve (legacy: only roles[0])
  → Improve: is_superuser flag (legacy: string compare on 'Super Admin')
  → backend/apps/accounts/models.py (PermissionGroup/Module/Role/RolePermission)
  → backend/apps/core/permissions.py · management/commands/seed_foundation.py
  → GET /api/v1/auth/me/ · /auth/roles/ · /auth/permission-groups/
  → frontend/src/lib/permissions.ts · providers/auth-provider.tsx · lib/navigation.ts
  → apps/accounts/tests/test_permissions.py  (11 tests)

mks/application/controllers/Sessions.php · admin/Endofterm.php:38
  → FR-SET-001  Academic years and terms
  → Improve: AcademicTerm is a real entity (legacy: hardcoded PHP array)
  → backend/apps/schoolsettings/models.py (AcademicYear, AcademicTerm)
  → /api/v1/settings/academic-years/ · academic-terms/ · current-context/
  → frontend/src/app/(app)/settings/academic/
  → apps/schoolsettings/tests/test_settings.py

mks/application/controllers/Studentfee.php:459-477
  → BR-BIL-002  Document numbering
  → Deprecate: COUNT(*)+1 → row-locked monotonic sequence
  → backend/apps/schoolsettings/services/numbering_service.py
  → /api/v1/settings/number-sequences/
  → apps/schoolsettings/tests/test_settings.py::test_number_allocation_is_monotonic
```

---

## Module 1 — Academic Structure

**Status:** DONE · **Tests:** 52 module tests (110 suite-wide, all passing)

### Class levels & sections

```
mks/application/controllers/Classes.php
mks/application/models/Class_model.php · Classsection_model.php
  → FR-ACAD-001  Define class levels and their sections
  → BR-ACAD-001  Class name unique                    [Preserve]
     legacy: Class_model::class_exists()
     → ClassLevel.name unique=True
     → apps/academics/tests/test_structure.py::test_class_level_name_is_unique
  → BR-ACAD-002  Class created with ≥1 section, atomically   [Preserve]
     legacy: Classes.php required sections[]; Classsection_model::add() txn
     → apps/academics/services/structure_service.py::create_class_level
     → POST /api/v1/academics/class-levels/
     → frontend/src/features/academics/class-levels.tsx
     → test_create_class_level_requires_at_least_one_section
  → BR-ACAD-003  Deleting a class removes its class-sections  [Preserve]
     legacy: Class_model::remove() manual delete (no FKs existed)
     → FK on_delete=CASCADE
     → test_deleting_class_level_cascades_class_sections
  → BR-ACAD-004  Section name unique                  [Improve]
     legacy: Sections.php validated `required` only — duplicates accepted
     → Section.name unique=True
     → test_section_name_is_unique · test_parity_section_uniqueness_is_new
  → BR-ACAD-010  Explicit class ordering              [Improve]
     legacy: no ordering column; ordered by id, so "Grade 10" < "Grade 2"
     → ClassLevel.sequence
     → test_class_levels_order_by_sequence_not_insertion
  → BR-ACAD-011  In-use structure cannot be deleted    [Improve]
     legacy: zero FKs across 177 tables → orphaned teacher_subjects rows
     → structure_service._assert_class_section_unused → HTTP 409
     → test_class_level_in_use_cannot_be_deleted · test_delete_section_in_use_returns_409
```

### Subjects

```
mks/application/controllers/admin/Subject.php · models/Subject_model.php
  → FR-ACAD-002  Maintain the subject catalogue
  → BR-ACAD-005  Subject code unique when supplied     [Improve]
     legacy: `subjects.code` plain varchar; production data has blanks
     → UniqueConstraint(code) condition=~Q(code="")
     → GET/POST /api/v1/academics/subjects/
     → frontend/src/features/academics/subjects.tsx
     → test_subject_code_unique_when_present · test_blank_subject_codes_do_not_collide
```

### Subject allocation & class teachers

```
mks/application/controllers/admin/Teacher.php
mks/  DB: teacher_subjects (session_id, class_section_id, subject_id, teacher_id)
  → FR-ACAD-003  Allocate subjects to teachers per class, per year
  → BR-ACAD-006  Allocation is year-scoped             [Preserve]
     → SubjectAllocation + unique(academic_year, class_section, subject)
     → /api/v1/academics/subject-allocations/
     → test_subject_allocated_once_per_class_section_per_year
     → test_parity_subject_allocation_is_year_scoped_preserved

mks/  DB: class_teacher (id, class_id, staff_id, section_id)  ← no session column
  → FR-ACAD-004  Assign class teachers
  → BR-ACAD-007  Class teacher is year-scoped          [Improve]
     legacy: assignment leaked into every future year
     → ClassTeacher.academic_year + unique primary per class-section per year
     → /api/v1/academics/class-teachers/
     → test_class_teacher_is_year_scoped · test_parity_class_teacher_year_scoping_is_new

mks/application/models/Class_model.php::get()  ← `role_id == 2` hardcode
  → FR-ACAD-005  Teachers see only their own classes
  → BR-ACAD-009  Own-class scoping                     [Preserve intent / Improve mechanism]
     legacy: hardcoded role id + class_teacher='yes' flag
     → structure_service.own_class_sections() — driven by allocation data
     → GET /api/v1/academics/class-sections/?mine=true
     → test_teacher_sees_only_their_own_class_sections
     → test_mine_filter_scopes_class_sections_for_a_teacher
```

### Timetable

```
mks/application/controllers/admin/Timetable.php
mks/  DB: timetables (day_name varchar, start_time varchar, end_time varchar)
  → FR-ACAD-006  Schedule lessons
  → BR-ACAD-008  Real time types                       [Deprecate legacy storage]
     legacy: varchar(50) times — not comparable in SQL
     → TimetableSlot.start_time/end_time TimeField; day_of_week IntegerChoices
     → test_parity_timetable_times_are_real_times_not_strings
  → BR-ACAD-012  Slot must end after it starts         [Improve]
     → CheckConstraint timetableslot_end_after_start
     → test_slot_must_end_after_it_starts
  → BR-ACAD-013  Teacher not double-booked             [Improve]
  → BR-ACAD-014  Class-section not double-booked       [Improve]
  → BR-ACAD-015  Room not double-booked                [Improve]
     legacy: admin/Timetable.php had NO clash check of any kind
     → apps/academics/services/timetable_service.py::assert_no_clash → HTTP 409
     → GET /api/v1/academics/timetable-slots/class-week/ · teacher-week/
     → frontend/src/features/academics/timetable.tsx
     → apps/academics/tests/test_timetable.py (14 tests)
     → test_timetable_clash_returns_409_with_a_useful_message
     → test_parity_timetable_clash_detection_is_new
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `Class_model::get()` role-id branching | Replaced by data-driven `own_class_sections()` (BR-ACAD-009) |
| `timetables.day_name` varchar | Replaced by `DayOfWeek` integer choices |
| `academics.promotion` permission | Deferred to Module 2 (Learners) — **now delivered there** |

---

## Module 2 — Learner Information

**Status:** DONE · **Tests:** 68 module tests (178 suite-wide, all passing)

### Learners & admission

```
mks/application/controllers/Student.php
mks/application/models/Student_model.php
mks/  DB: students (57 columns)
  → FR-LRN-001  Admit and maintain learners
  → BR-LRN-001  Admission number unique, optionally auto-allocated  [Preserve+Improve]
     legacy: is_unique[students.admission_no] in the FORM only — no index, so
             two concurrent admissions could take the same number
     → Learner.admission_no unique=True
     → admission_service.allocate_admission_no() via NumberSequence "admission_no"
     → POST /api/v1/learners/learners/  (admission_no optional)
     → frontend/src/features/learners/admit-learner-dialog.tsx
     → test_admission_number_is_unique_at_the_database
     → test_admission_number_is_allocated_from_a_sequence
  → BR-LRN-002  Portal passwords are hashed                         [Deprecate]
     legacy: 6-char random password stored PLAINTEXT in users.password —
             varchar(50), too short to hold a bcrypt hash
     → admission_service._provision_login(), must_change_password=True
     → test_learner_login_password_is_hashed
     → test_parity_passwords_are_never_plaintext
  → BR-LRN-007  Withdraw a learner                                  [Preserve+Improve]
     legacy: is_active='no' + disable_at, but the users row stayed ACTIVE
     → admission_service.set_learner_active() disables the login too
     → POST /api/v1/learners/learners/{id}/set-active/
     → test_withdrawing_a_learner_also_disables_their_login
  → BR-LRN-008  Real date types                                     [Deprecate]
     legacy: dob and admission_date were varchar(100)
     → DateField
  → BR-LRN-010  Country-specific fields dropped                     [Deprecate]
     legacy: rte, cast, adhar_no, samagra_id, ifsc_code — from the Indian
             codebase this was forked from; meaningless for a Zimbabwean school
     → test_parity_country_specific_fields_are_not_reproduced
```

### Guardians & siblings

```
mks/  DB: students.father_*/mother_*/guardian_* (~15 columns) + users role='parent'
  → FR-LRN-002  Record guardians and link them to learners
  → BR-LRN-003  Guardian is a first-class record, M2M to learners   [Improve]
     legacy: guardian data denormalised onto students; one parent LOGIN per
             family via students.parent_id; no way to record two contactable
             parents separately or share a guardian across families
     → Guardian + LearnerGuardian(relationship, is_primary)
     → POST /api/v1/learners/learners/{id}/guardians/
     → test_parity_guardians_are_normalised
  → BR-LRN-012  Exactly one primary guardian per learner            [Improve]
     → UniqueConstraint(learner) where is_primary; service demotes the previous
     → test_only_one_primary_guardian_per_learner
  → BR-LRN-005  Siblings share a guardian                           [Improve]
     legacy: derived from students.parent_id, while a `student_sibling` table
             sat entirely UNUSED — no code references it
     → Learner.siblings(); GET /api/v1/learners/learners/{id}/siblings/
     → test_siblings_are_learners_sharing_a_guardian
     → test_parity_student_sibling_table_is_not_reproduced
```

### Enrolment, transfer & promotion

```
mks/  DB: student_session (session_id, student_id, class_id, section_id,
                           transport_fees float, fees_discount float)
mks/application/controllers/admin/Stdtransfer.php
  → FR-LRN-003  Place learners in classes, per year
  → BR-LRN-006  Enrolment is the year-scoped placement record       [Preserve]
     → Enrolment(learner, academic_year, class_section, roll_no)
     → /api/v1/learners/enrolments/ · /learners/class-register/
     → test_parity_enrolment_is_the_year_scoped_placement_record
  → BR-LRN-011  One enrolment per learner per year                  [Improve]
     legacy: no unique constraint — a learner could hold two placements at once
     → UniqueConstraint(learner, academic_year); service returns 409
     → test_a_learner_is_enrolled_once_per_year
  → BR-LRN-009  No money on the placement record                    [Deprecate]
     legacy: student_session carried transport_fees and fees_discount as FLOATS
     → moved to Billing; float is never an acceptable money type here
     → test_parity_money_is_not_stored_on_enrolment
  → FR-LRN-004  Transfer within a year                              [Preserve]
     legacy: Stdtransfer.php overwrote class_id/section_id in place
     → enrolment_service.transfer(); POST /enrolments/{id}/transfer/
     → test_parity_transfer_updates_placement_in_place
  → BR-LRN-013  Promotion INSERTS next year; never edits this year  [Improve] ★
     legacy: promotion UPDATED student_session in place, destroying the previous
             year's placement — last year's class lists, and every report that
             joined through them, silently changed
     → enrolment_service.promote(); POST /api/v1/learners/promote/
     → gated on academics.promotion + the `approve` action
     → test_promotion_creates_next_year_and_preserves_history
     → test_parity_promotion_preserves_history
  → BR-LRN-014  Only active learners are promoted                   [Improve]
  → BR-LRN-015  Promotion is idempotent                             [Improve]
     → test_promotion_is_idempotent · test_inactive_learners_are_not_promoted
```

### Reports & reference data

```
mks/application/controllers/Student.php (csv_helper)
  → FR-LRN-005  Export learners as CSV                              [Preserve]
     → GET /api/v1/learners/learners/export/ (honours the active filters)
     → test_csv_export · test_parity_csv_export_exists

mks/  DB: categories · school_houses · student_doc
  → LearnerCategory · House · LearnerDocument
  → /api/v1/learners/categories/ · /houses/ · /documents/
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `student_sibling` table | Dead — no code references it (BR-LRN-005) |
| `users.childs` text list | Denormalised child-id list, written once at creation and never updated when siblings were added; the real lookup used `parent_id` |
| `students.rte` / `cast` / `adhar_no` / `samagra_id` / `ifsc_code` | Indian-codebase remnants (BR-LRN-010) — **raise with the owner if any were repurposed** |
| `students.route_id` / `vehroute_id` / `hostel_room_id` | Duplicated on both `students` and `student_session`; these belong to Transport and Dormitory |
| `student_session.transport_fees` / `fees_discount` | Money on a placement record, stored as float (BR-LRN-009) |

---

## Module 3 — Staff / HR base

**Status:** DONE · **Tests:** 52 module tests (230 suite-wide, all passing)

**Scope:** profiles, departments, designations and role assignment only.
Payroll, leave and staff attendance are separate roadmap modules.

### Departments & designations

```
mks/  DB: department (department_name) · staff_designation (designation)
mks/  DB: fd_department (a SECOND, unrelated department list)
  → FR-STF-001  Maintain departments and designations
  → BR-STF-002  Both are real foreign keys                          [Improve] ★
     legacy: staff.department and staff.designation were varchar(100)
             holding the lookup id AS A STRING, with no constraint — and the
             form's placeholder was never excluded, so the literal string
             'select' was written to the database for several live staff
     → Department / Designation FKs, null when genuinely unset
     → /api/v1/hr/departments/ · /hr/designations/
     → test_parity_department_is_a_real_foreign_key
     → test_parity_missing_department_is_null_not_a_sentinel
  → in-use protection: PROTECT + 409 rather than orphaning staff
     → test_department_in_use_returns_409
```

### Staff profiles

```
mks/application/controllers/admin/Staff.php
mks/application/models/Staff_model.php
mks/  DB: staff (47 columns)
  → FR-STF-002  Onboard and maintain staff
  → BR-STF-001  employee_id unique, optionally auto-allocated       [Preserve+Improve]
     legacy: UNIQUE KEY employee_id existed (one of the few real constraints),
             but the value was typed by hand
     → NumberSequence "employee_id"; POST /api/v1/hr/staff/
     → test_parity_employee_id_uniqueness_preserved
  → BR-STF-003  Every staff member has one login account            [Preserve]
     legacy: staff.password (bcrypt — correct) AND a separate users.user_id
     → StaffProfile.user OneToOne → accounts.User (user_type='staff')
  → BR-STF-005  Leaving date is nullable                            [Improve]
     legacy: date_of_leaving was `date NOT NULL`, so every serving staff member
             carried MySQL's zero-date '0000-00-00'
     → test_parity_leaving_date_is_nullable
  → BR-STF-006  Deactivating disables the login                     [Improve]
     legacy: flipped staff.is_active but left the account able to sign in
     → staff_service.set_staff_active(); POST /hr/staff/{id}/set-active/
     → test_parity_deactivating_also_disables_the_login_is_new
  → BR-STF-007  Documents are rows, not fixed columns               [Improve]
     legacy: four FIXED slots — resume, joining_letter, resignation_letter and
             ONE other_document_name/file pair
     → StaffDocument; test_parity_documents_are_unlimited
```

### Roles

```
mks/application/models/Staff_model.php::checkLogin()
mks/  DB: staff_roles (66 rows in production)
  → FR-STF-003  A staff member may hold several roles
  → BR-STF-004  All roles resolve                                   [Improve] ★
     legacy: `$record->roles = array($roles[0]->name => $roles[0]->role_id)`
             — only the FIRST role was ever loaded into the session, silently
             dropping the rest, despite staff_roles being a real M2M
     → staff_service.assign_roles(); POST /api/v1/hr/staff/{id}/roles/
     → frontend/src/app/(app)/staff/[id]/page.tsx  (role checkboxes)
     → test_staff_can_hold_several_roles — asserts BOTH roles' permissions
       appear in the resolved map
     → test_parity_all_roles_resolve
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `staff.basic_salary` (**varchar(200)**), `payscale`, `account_title`, `bank_account_no`, `bank_name`, `bank_branch` | Deferred to **Payroll**, where money is `MoneyField` (BR-STF-008). Modelling them here would repeat the varchar-money mistake |
| `staff.epf_no`, `staff.ifsc_code` | Indian Employees' Provident Fund and an Indian bank routing code — remnants of the forked codebase (BR-STF-009) |
| `fd_department` | A second, unrelated department list (Canteen / Computer Science / Sports) alongside `department` (INFANT DEPARTMENT / CLEANING DEPARTMENT). One `Department` model; **if the second list is a genuinely different concept it needs its own name, not a duplicate table** |
| `staff.father_name`, `mother_name` | Not used by any staff workflow found in Step 1 |
| `staff.facebook` / `twitter` / `linkedin` / `instagram` | Social profile columns with no consumer in the legacy UI |
| `staff.shift`, `staff.location` | Free-text with no lookup or consumer; raise if actually used |

---

## Module 4 — Attendance

**Status:** DONE · **Tests:** 53 module tests (283 suite-wide, all passing)

### Attendance types

```
mks/  DB: attendence_type *(sic)* · staff_attendance_type
  → FR-ATT-001  Configurable attendance types
  → BR-ATT-001  Short codes are plain text                        [Deprecate] ★
     legacy: `key_value` stored RAW HTML —
             '<b class="text text-success">P</b>' — so presentation markup
             lived in a data column: unstylable, untranslatable, and an
             injection surface
     → AttendanceType.short_code, validated to reject < and >
     → PATCH /api/v1/attendance/types/{id}/
     → test_parity_no_html_in_the_database
  → One table for both registers                                  [Deprecate]
     legacy: two tables, identical structure, near-identical rows
     → test_parity_single_type_table
  → Behaviour keys off semantic codes, not ids                    [Improve]
     legacy: `attendence_type_id = 5` hardcoded for Holiday in the controller;
             the absent id read from config/mailsms.php
     → AttendanceCode choices + counts_as_absence / is_excluded_from_rate
     → test_parity_semantic_codes_replace_magic_ids
```

### Learner register

```
mks/application/controllers/admin/Stuattendence.php
mks/application/models/Stuattendence_model.php
mks/  DB: student_attendences
  → FR-ATT-002  Take and correct the daily register
  → BR-ATT-002  One mark per learner per day                      [Improve] ★
     legacy: NO unique constraint. Insert-vs-update was decided by a hidden
             `attendendence_id` form field; a stale value or a double submit
             wrote a second mark, and every count query double-counted it
     → UniqueConstraint(enrolment, date) + service upsert
     → POST /api/v1/attendance/register/mark/
     → frontend/src/features/attendance/register.tsx
     → test_parity_no_duplicate_marks
  → BR-ATT-003  Marks must belong to the class being taken        [Improve]
     legacy: looped whatever enrolment ids the form posted, unchecked
     → test_parity_cross_class_marking_rejected
  → BR-ATT-004  Whole-class holiday in one action                 [Preserve+Improve]
     → POST /api/v1/attendance/register/holiday/
  → BR-ATT-007  No registers for future dates                     [Improve]
     legacy: accepted any date the form supplied
     → test_parity_future_dates_rejected
  → Register sheet lists marked AND unmarked learners             [Preserve]
     legacy: LEFT JOIN in searchAttendenceClassSection, as a hand-built SQL
             string; same behaviour here via the ORM
     → GET /api/v1/attendance/register/
```

### Absence notification

```
mks/application/controllers/admin/Stuattendence.php:102-110
  → FR-ATT-003  Report newly-absent learners for guardian notification
  → BR-ATT-006  Corrections count as newly absent                 [Improve] ★
     legacy: absentees were collected ONLY inside the INSERT branch, so
             correcting a learner from present to absent notified nobody
     → mark_learner_register() returns `newly_absent`, comparing against the
       previous mark
     → test_parity_correcting_to_absent_now_reports_it
  → NOTE: dispatch (SMS/email) lands with the Messaging module. The list is
    returned by the API meanwhile, so nothing is silently dropped.
```

### Reporting

```
mks/application/models/Stuattendence_model.php::count_attendance_obj()
  → FR-ATT-004  Attendance totals, rates and class reports
  → BR-ATT-005  Holidays excluded from the attendance rate        [Improve]
     legacy: counted rows per type and nothing more — no rate existed, and no
             notion that a school closure is not a learner's absence
     → learner_attendance_summary() / class_attendance_summary()
     → GET /api/v1/attendance/summary/ · /attendance/report/
     → CSV via ?export=csv  (NOT ?format= — DRF reserves that for content
       negotiation and would 404 looking for a renderer)
     → frontend/src/app/(app)/attendance/report/
     → test_parity_attendance_rate_is_new
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `attendence_type.key_value` HTML | Presentation in a data column (BR-ATT-001) |
| `staff_attendance_type` table | Duplicate of `attendence_type` |
| `student_attendences.is_active` varchar `'yes'/'no'` vs `staff_attendance.is_active` int | Same concept, two types, two tables — both now native booleans on the type |
| The misspelling `attendence` | Corrected throughout |

---

## Module 5 — Homework

**Status:** DONE · **Tests:** 46 module tests (329 suite-wide, all passing)

**Scope note:** legacy homework is *assign + teacher records completion*. There
is no learner-side submission anywhere in `Homework.php` — `homework_evaluation`
is the teacher marking each learner Complete/Incomplete. That scope is preserved;
a submission workflow would be new functionality, not parity.

### Assignment

```
mks/application/controllers/Homework.php
mks/application/models/Homework_model.php
mks/  DB: homework (class_id, section_id, homework_date, submit_date, …)
  → FR-HW-001  Set homework for a class and subject
  → BR-HW-001  Homework belongs to an academic year               [Improve] ★
     legacy: `homework` had class_id and section_id but NO session column, and
             Homework_model joined student_session on class+section with no
             session filter — so learners from EVERY past year in that
             class-section appeared on the evaluation list. The
             group_by(student_id) hid the duplicate rows without fixing it
     → Homework.academic_year + evaluation_sheet() scoped to it
     → test_evaluation_sheet_only_lists_this_years_learners
     → test_parity_homework_is_year_scoped
  → BR-HW-002  Due date cannot precede the assigned date          [Improve]
     legacy: neither date validated; `submit_date` was `date NOT NULL` with no
             default, so zero-dates were routine
     → CheckConstraint homework_due_on_or_after_assigned
     → test_parity_dates_are_validated
  → BR-HW-006  Subject must be allocated to that class that year  [Improve]
     legacy: the form listed every subject, so homework could be set for a
             subject the class is not taught
     → homework_service.assign_homework() checks SubjectAllocation → 409
     → frontend subject picker is driven by the same allocations
     → test_parity_subject_must_be_taught_to_the_class
  → description is TextField                                      [Improve]
     legacy: varchar(500), silently truncated under MySQL's non-strict mode
     → test_parity_description_is_not_length_capped
```

### Evaluation

```
mks/  DB: homework_evaluation (homework_id, student_id, date, status varchar(100))
  → FR-HW-002  Record completion per learner
  → BR-HW-003  One evaluation per learner per homework            [Improve]
     legacy: no unique constraint — re-evaluating inserted a second row and the
             report counted both
     → UniqueConstraint(homework, enrolment) + service upsert
     → POST /api/v1/homework/homework/{id}/evaluate/
     → test_parity_one_evaluation_per_learner
  → BR-HW-004  Status is a constrained choice                     [Improve]
     legacy: varchar(100) free text; only 'Complete'/'Incomplete' were ever
             written, with nothing enforcing it
     → EvaluationStatus choices (complete / incomplete / not_submitted / excused)
     → test_parity_status_is_constrained
  → BR-HW-005  Only learners in that class can be evaluated       [Improve]
     legacy: looped whatever student ids the form posted
     → test_parity_cross_class_evaluation_rejected
  → Evaluation attaches to Enrolment, not the learner             [Improve]
     legacy: bare student_id lost which year/class the work was set in
     → GET /api/v1/homework/homework/{id}/evaluations/
     → frontend/src/app/(app)/homework/[id]/
```

### Reporting

```
mks/application/controllers/Homework.php::getreport()
  → FR-HW-003  Homework completion rollup
  → homework_service.homework_report(); GET /api/v1/homework/report/
  → CSV via ?export=csv  (NOT ?format= — DRF reserves it)
  → test_report_endpoint_and_csv
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `homework.created_by` / `evaluated_by` as bare ints | Audit columns with no foreign key behind them — now real FKs to StaffProfile |
| `homework_evaluation.student_id` | Points at the learner, losing the year/class context — now the Enrolment |
| `homework.homework_date` / `create_date` / `submit_date` | Three overlapping dates with unclear semantics — now `assigned_on` and `due_on` |
| `homework.description` varchar(500) | Too short for real instructions |

---

## Module 6 — Examinations & Results

**Status:** DONE · **Tests:** 61 module tests (all passing)

The Blueprint flagged this as *"critical academic module — trace calculations
carefully"*. Three of the defects below silently corrupted marks or percentages.

### Exams and papers

```
mks/application/controllers/admin/Exam.php · Examschedule.php
mks/  DB: exams (sesion_id [sic]) · exam_schedules
  → FR-EXM-001  Define exams and their papers
  → BR-EXM-001  Exam is year AND term scoped                      [Improve]
     legacy: `exams.sesion_id` only — no term, though reporting and billing
             are both term-based
     → Exam.academic_year + Exam.term, validated to match
  → BR-EXM-004  Pass mark cannot exceed the full mark             [Improve]
     legacy: unvalidated, so a paper could be made unpassable
     → CheckConstraint exampaper_pass_lte_full
  → BR-EXM-010  Results hidden until the exam is published        [Improve]
     legacy: no publication gate — a mark appeared on the report the moment it
             was typed, mid-marking
     → Exam.is_published; POST /api/v1/examinations/exams/{id}/publish/
       gated on the `approve` action
  → paper times are TimeField                                     [Deprecate]
     legacy: `start_to` / `end_from` varchar(50), and misnamed
```

### Marks entry

```
mks/application/controllers/admin/Mark.php
mks/  DB: exam_results (get_marks float(10,2), attendence varchar(10))
  → FR-EXM-002  Record marks per learner per paper
  → BR-EXM-003  Marks cannot exceed the paper's full mark         [Improve] ★
     legacy Mark.php:207 wrote the posted value straight to the database with
     NO upper bound — 150 out of 100 was accepted, and every percentage derived
     from it was wrong
     → marks_service.record_marks() → 409; ExamResult.clean() as a second guard
     → test_parity_marks_are_bounded_by_the_full_mark
  → BR-EXM-006  An absent learner has NO mark, not a zero         [Improve] ★
     legacy initialised `$record['get_marks'] = 0;` and only overwrote it if a
     value was posted, so a learner who missed the paper was stored identically
     to one who sat it and scored nothing — and both depressed the average
     → marks_obtained nullable + was_present; DB check constraint forbids both
     → test_parity_absence_is_not_a_zero
  → BR-EXM-002  One result per learner per paper                  [Improve]
     legacy: no unique constraint on (exam_schedule_id, student_id)
  → BR-EXM-005  Marks are Decimal                                 [Deprecate]
     legacy: float(10,2)
  → BR-EXM-009  Only learners in the paper's class can be marked  [Improve]
  → POST /api/v1/examinations/papers/{id}/marks/record/
     gated on `examinations.mark` (not `examinations.schedule`) via the new
     `permission_module_map` — scheduling and marking are different concerns
  → frontend/src/features/examinations/marks-entry.tsx
```

### Grading and report cards

```
mks/application/controllers/admin/Endofterm.php
mks/  DB: grades  (GradeScale/GradeBand already delivered in Foundation)
  → FR-EXM-003  Grade and report on results
  → BR-EXM-007  Percentage uses the paper's real full mark        [Improve] ★
     legacy Endofterm.php:174 computed
       `$percentage = ($mark / 100) * 100;   // since full mark is 100`
     — a no-op hardcoding 100, while `exam_schedules.full_marks` was a real
     column that could hold anything. Any paper not out of 100 produced a wrong
     percentage and therefore a wrong comment band
     → ExamResult.percentage; 30/50 is 60%, not 30%
     → test_parity_percentage_uses_the_papers_real_full_mark
  → BR-EXM-008  Grade lookup cannot be ambiguous                  [Improve]
     legacy get_grade_from_db() ran `mark_from <= m AND mark_upto >= m` and took
     the FIRST row, with no active filter and nothing preventing overlapping
     bands. GradeBand forbids overlap, so at most one band matches; a gap
     returns None rather than a silently wrong grade
  → Aggregates use real totals, not an average of percentages; absent papers
    are excluded from the denominator rather than counted as zero
  → GET /api/v1/examinations/report-card/ · /exams/{id}/results/ (+ CSV)
```

### API contract fix found here

```
DRF's JSON encoder renders a raw `Decimal` as a FLOAT. Serializer fields avoid
that via COERCE_DECIMAL_TO_STRING, but a Decimal in a hand-built report dict
does not pass through a field — so marks would have crossed the wire as JSON
floats, violating API_CONVENTIONS §8.
  → apps/core/serialization.py::stringify_decimals(), applied at the view
    boundary for report-card and class-results payloads
  → test_parity_marks_cross_the_wire_as_strings
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `exam_results.get_marks` `float(10,2)` | Wrong type for a value that is summed, averaged and compared (BR-EXM-005) |
| `exam_results.student_id` | Points at the learner, losing year/class context — now the Enrolment |
| `exam_results.attendence` varchar(10) | Free-text presence flag — now a boolean plus a nullable mark |
| `exam_schedules.start_to` / `end_from` | varchar times, and misnamed |
| `exams.sesion_id` | Misspelled, and year-only |

---

## Module 7 — Billing Management

**Status:** DONE · **Tests:** 68 module tests

The module the whole Phase 1 audit pointed at. Legacy contains **four live
defects** here, so most of the parity suite asserts a deliberate departure from
legacy behaviour rather than a reproduction of it.

### The defect that shaped the design

```
mks/application/models/Studentfeemaster_model.php::fee_deposit()
  → BR-BIL-001  A payment is a ROW                                 [Deprecate] ★
     legacy:
        $a = json_decode($row->amount_detail, true);
        $inv_no = max(array_keys($a)) + 1;
        $a[$inv_no] = $data['amount_detail'];
        $this->db->update('student_fees_deposite', $data);
     Every payment was an entry inside a JSON object in a TEXT column, keyed by
     an incrementing inv_no. Consequences:
       * no SUM() — every total was computed in PHP, or inside a view file
       * read-modify-write with no row lock: two concurrent payments computed
         the same inv_no and one silently overwrote the other
       * a payment could not be indexed, joined or constrained — which is why
         `student_fees_discounts.payment_id` was a varchar(50) holding
         "{deposit_id}/{inv_no}", a string pseudo-FK pointing INTO the blob
  → Payment + PaymentAllocation, both real rows with real foreign keys
  → test_parity_payments_are_rows_not_a_json_blob
  → test_parity_no_string_pseudo_foreign_keys
```

### Fee structure

```
mks/  DB: fee_groups · fee_session_groups · fee_groups_feetype · feetype · feecategory
  → FR-BIL-001  Define what is charged
  → FeeCategory · FeeType · FeeStructure · FeeStructureLine
  → BR-BIL-011  Billing is TERM-scoped                             [Improve]
     legacy scoped fees to the academic YEAR (fee_session_groups.session_id);
     per owner decision OQ-2 the school bills per term
     → test_parity_billing_is_term_scoped
  → /api/v1/billing/fee-structures/ · fee-types/ · discounts/
```

### Invoicing

```
mks/  DB: student_fees_master (amount float(10,2))
  → FR-BIL-002  Raise what a learner owes
  → BR-BIL-009  All money is Decimal                               [Deprecate]
     legacy `student_fees_master.amount` was float(10,2) while the
     `fee_groups_feetype.amount` it derived from was decimal(10,2) — two money
     types in one chain
  → BR-BIL-015  One invoice per enrolment per term per structure   [Improve]
  → BR-BIL-016  Totals recomputed from rows, never trusted         [Improve]
  → BR-BIL-019  Status derived from money, not free text           [Improve]
     legacy had no invoice status at all; "paid" was whatever a report computed
     — and that computation was the broken one below
  → POST /api/v1/billing/invoices/raise-for-class/  (idempotent)
  → frontend/src/app/(app)/billing/invoices/
```

### Payments and allocation

```
mks/application/controllers/Studentfee.php::addstudentfee()
  → FR-BIL-003  Receive and allocate money
  → BR-BIL-002  Receipt numbers from a sequence                    [Deprecate] ★
     legacy: `"REC" . sprintf('%04s', COUNT(*) + 1)` — a COUNT, not a MAX, so
     deleting any deposit made the next receipt collide with an existing one
     → numbering_service.allocate("fee_receipt") + unique constraint
     → test_parity_receipt_numbers_cannot_collide
     → test_deleting_a_payment_does_not_reuse_its_number
  → BR-BIL-005  The collector is recorded                          [Deprecate]
     legacy appended an UNDEFINED `$collected_by` to the description, so the
     collector's identity was lost from every receipt
  → BR-BIL-007  The money write is permission-gated                [Improve]
     legacy's addstudentfee() had NO permission check at all
  → BR-BIL-012  An allocation cannot exceed the receipt            [Improve]
  → BR-BIL-013  An allocation cannot exceed the invoice balance    [Improve]
     legacy validated neither — a fee could be overpaid into a negative balance
  → unallocated credit on account is representable                 [Improve]
     legacy could not express it: a payment existed only INSIDE one fee's blob
  → POST /api/v1/billing/payments/ · payments/{id}/allocate/ · receipt/
  → frontend/src/features/billing/receive-payment-dialog.tsx
```

### Discounts

```
mks/  DB: fees_discounts · student_fees_discounts
  → BR-BIL-006  Discounts actually apply                           [Deprecate] ★
     legacy `addstudentfee()` passed an UNDEFINED `$student_fees_discount_id`
     to `fee_deposit()`, so the branch setting `status = 'applied'` never ran —
     discounts were assigned but never took effect
  → BR-BIL-017  A discount cannot take an invoice below zero       [Improve]
  → percentage discounts added (legacy supported only a fixed amount)
  → POST /api/v1/billing/invoices/{id}/apply-discount/  (approval-gated)
```

### Reporting

```
mks/application/models/Studentfeemaster_model.php::get_outstanding_fees()
  → BR-BIL-004  Outstanding counts payments received               [Deprecate] ★
     legacy:
        $amount_detail = json_decode($row['amount_detail'], true);
        $paid_amount = isset($amount_detail['amount']) ? ... : 0;
     but fee_deposit() nests payments under inv_no keys — {"1": {...}} — so
     `$amount_detail['amount']` was NEVER set, paid was always 0, and the BI
     outstanding-fees dashboard showed every learner owing the full fee
     regardless of what they had paid. Called live from admin/Bireports.php:141
  → invoicing_service.outstanding_report() — total minus SUM(allocations)
  → GET /api/v1/billing/outstanding/ (+ ?export=csv) · /billing/statement/
  → frontend/src/app/(app)/billing/outstanding/
  → test_parity_outstanding_report_counts_payments
```

### A bug the tests caught during this module

```
recalculate_invoice() originally summed `invoice.lines.all()` and
`invoice.discounts.all()`. The InvoiceViewSet uses prefetch_related on both, so
an invoice loaded through the API carried a PREFETCHED cache — stale the moment
a discount was added. Applying a discount through the API therefore computed a
discount total of zero and left the invoice mis-totalled.
  → now aggregates against the database with Sum(), ignoring prefetch caches
  → caught by test_apply_discount_endpoint
```

### Not carried forward

| Legacy | Reason |
|---|---|
| `student_fees_deposite.amount_detail` JSON blob | BR-BIL-001 — payments are rows |
| `student_fees_discounts.payment_id` varchar "{id}/{inv_no}" | A string pseudo-FK into the blob |
| `student_fees_master.amount` float(10,2) | Money is Decimal |
| `Studentfee::addstudentfee()` `$id = 126`, the unreachable branch, `$collected_by`, `$student_fees_discount_id` | Dead code and undefined variables — not ported |
| Hard deletes of fees and deposits | Invoices and payments are soft-deleted financial history |

---

## Module 8 — Multi-Currency

Legacy source: `Currency.php` · `Internationalcurrencies.php` · `Homecurrencies.php` ·
`Dailyrates.php` · `Historyrates.php` · models `Currency_model` /
`Currencies_model` / `Homecurrencies_model` / `Dailyrates_model` · consumed by
**nine** controllers (`admin/Trialbalance`, `admin/Incomestatement`,
`admin/Feessummary`, `admin/Cashflowstatement`, `admin/Outstanding`,
`admin/Transaction`, `admin/Bireports`, `Jornal`, `multicurrency1`).

Legacy tables: `currency` · `currency_table` · `home_currency` · `bank_rates` ·
`bank_rates_history`.

```
mks/application/controllers/Dailyrates.php
  → FR-CUR-001 record a daily rate per currency
  → BR-CUR-002 the rate in force is the latest effective_from <= the date
  → backend/apps/currency/services/currency_service.py::rate_on
  → GET  /api/v1/currency/exchange-rates/current/?on_date=
  → frontend/src/app/(app)/settings/exchange-rates/
  → test_rate_in_force_is_the_most_recent_on_or_before_the_date

mks/application/controllers/Dailyrates.php::edit
  → FR-CUR-002 correcting a rate must not destroy the previous one
  → BR-CUR-007 rates are append-only
  → backend/apps/currency/services/currency_service.py::register_rate
  → POST /api/v1/currency/exchange-rates/   (no PUT/PATCH/DELETE — 405)
  → frontend/src/features/currency/record-rate-dialog.tsx
  → test_parity_editing_a_rate_cannot_destroy_the_previous_one

mks/application/controllers/admin/Feessummary.php:154-190
  → FR-CUR-003 convert an amount between currencies
  → BR-CUR-004 cross-rates triangulate through the base
  → BR-CUR-005 a pair can never disagree with its own inverse
  → backend/apps/currency/services/currency_service.py::convert
  → POST /api/v1/currency/convert/
  → frontend/src/features/billing/receive-payment-dialog.tsx  (preview only)
  → test_parity_a_pair_cannot_disagree_with_its_own_inverse

mks/application/controllers/Homecurrencies.php
  → FR-CUR-004 exactly one base currency
  → BR-CUR-001 the base rate is 1 by definition, not a stored value
  → backend/apps/currency/services/currency_service.py::set_base_currency
  → POST /api/v1/settings/currencies/{id}/set-base/
  → frontend/src/app/(app)/settings/currencies/
  → test_parity_one_base_currency_is_enforced_by_the_database

mks/application/controllers/Studentfee.php  (payment in a non-home currency)
  → FR-CUR-005 a receipt records what was tendered and the rate used
  → BR-CUR-008 the rate is pinned at receipt time, never re-applied
  → backend/apps/billing/services/payment_service.py::receive_payment
  → POST /api/v1/billing/payments/   {"tender_currency": "ZAR"}
  → frontend/src/features/billing/receive-payment-dialog.tsx
  → test_the_receipt_does_not_change_when_a_new_rate_is_entered

(OQ-4 — legacy data migration)
  → FR-CUR-006 legacy varchar rates must be parsed or rejected, never guessed
  → BR-CUR-009 an unparseable rate is a rejection, not a zero
  → backend/apps/currency/services/currency_service.py::parse_legacy_rate
  → GET /api/v1/currency/rate-integrity/?export=csv
  → frontend/src/app/(app)/settings/exchange-rates/  (rate-health panel)
  → test_legacy_rate_strings_that_must_be_rejected_not_guessed
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-CUR-002** ★ | **No report filtered rates by date.** All nine consuming controllers ran `SELECT * FROM bank_rates WHERE foreign_currency = ?` and took `->row()` — no `WHERE date`, no `ORDER BY`. Every historical figure was recomputed at whatever rate happened to be current, so re-running a March report in June changed the numbers | **Improve** — rate is a function of the transaction date |
| **BR-CUR-005** | `foreign_rate` and `home_rate` were two independently hand-typed `varchar(50)` values, consumed by two different formulas: `home_rate * amount` on one branch and `amount / foreign_rate` on the other. Nothing enforced reciprocity, so a round trip did not return the original figure | **Deprecate** — one rate per currency against the base |
| **BR-CUR-007** | `bank_rates_history` exists in the schema and is **empty in the production dump** — no code ever wrote to it. `Dailyrates::edit()` updated `bank_rates` in place, destroying the previous rate | **Deprecate** — append-only rates |
| **BR-CUR-001** | `home_rate` was a free-text box. Every production row holds `'1'`, and the code multiplies by it — a no-op that would silently scale every base-currency figure the day somebody typed something else | **Deprecate** — the base rate is not user-editable |
| **BR-CUR-003** | `$row1_rate->home_rate` was read with no null check. An unmatched currency gave null, `null * $amount` gave 0, and the money vanished from the report with nothing logged | **Improve** — raises `NoRateAvailable` |
| **P0 permissions** | `Dailyrates`, `Historyrates`, `Homecurrencies` and `Internationalcurrencies` all gated on `hasPrivilege('section', …)` — the **Academics section** permission. `Currency.php` gated on a `currency` code **absent from the permissions table**, making it Super-Admin-only. `Dailyrates::edit()` had **no gate at all** | **Deprecate** — `administration.exchange_rate`, granted to Accountant (full) and Cashier (read) |
| **Data model** | Three overlapping currency lists (`currency` 4 rows, `currency_table` 3 rows foreign-only, `home_currency` 1 row) with no key relating them. `Homecurrencies_model::add()` writes home-currency edits into **`currency_table`**, so editing the home currency silently did nothing to it | **Deprecate** — one `Currency` table |
| **Types** | Rates and dates are `varchar(50)`; the five tables mix `latin1` and `utf8mb4`; dates appear in **three different textual formats** (`2023-03-31`, `31-03-2023 07:37:22am`, `d-m-Y h:i:sa`) | **Deprecate** — `Decimal(18,8)` and `DateField` |
| **N+1** | The rate lookup ran *inside* the payment-detail loop — twice per line, on all nine reporting controllers | **Improve** — one indexed lookup |
| **Modelling** | `ECOCASH` is listed as a **currency**, and the conversion code compares a payment's `payment_mode` against a currency. Mobile money was modelled as a currency | **Deprecate** — `PaymentMethod` and `Currency` are separate; a learner can pay by EcoCash *in* USD |

### Not carried forward

| Legacy | Reason |
|---|---|
| `bank_rates.home_rate` | Always `'1'`; the base rate is a definition, not data |
| `bank_rates_history` | Never written to; superseded by append-only rates |
| `currency_table` and `home_currency` | Folded into the single `Currency` master |
| `ECOCASH` / `RTGS` as currency rows | `ECOCASH` is a payment method; `RTGS` is a settlement rail |
| `Dailyrates_model::check_data_exists()` / `class_exists()` | Query **`uniform_group`** — copy-paste from the uniforms module, dead code |
| `Dailyrates_model::displayrecordsById()` | Raw string interpolation into SQL — injection |
| `multicurrency1.php` | Already on the do-not-port list |

---

## Module 9 — Finance cluster (General Ledger · Journal · Cash Book · Bank Reconciliation)

Legacy source: `Cashbook.php` · `Cashbook_accounts.php` · `Jornal.php` *(sic)* ·
`Journal_accounts.php` · `Gl_accounts_types.php` · `Glledger_accounts.php` ·
`Glsub_accounts.php` · `Bankreconciliation.php` · `Make_deposits.php` ·
`admin/Trialbalance.php` · `admin/Incomestatement.php` · `admin/Balancesheet.php` ·
`admin/Cashflowstatement.php` · models `Cashbook_model`, `Jornal_model`,
`Bankrec_model` · **plus 2,890 lines of calculation inside three view files**
(`views/admin/financialreport/trialbal.php` 1,400 · `incomestate.php` 951 ·
`cashflow.php` 539) and `views/bankreconciliation/Bankrec_model12.php` — a model
living in the views directory.

Legacy tables: `glaccount_types` · `glledger_account` · `glsub_account` ·
`cashbook` · `cashbook_accounts` · `cashbook_temp` · `undeposited_funds` ·
`transfered_funds` · `journal` · `journal_accounts` · `journaltemp` · `bankrec` ·
`bankrec_yrperiod`.

```
mks/application/controllers/Jornal.php::index
  → FR-FIN-001 record a balanced transaction
  → BR-FIN-010 debits must equal credits · BR-FIN-011 at least two lines
  → backend/apps/finance/services/posting_service.py::create_entry
  → POST /api/v1/finance/entries/
  → frontend/src/features/finance/journal-entry-dialog.tsx
  → test_an_unbalanced_entry_is_refused · test_parity_an_entry_groups_its_lines

mks/application/controllers/Jornal.php::delete_temp
  → FR-FIN-002 an in-progress entry belongs to its author
  → BR-FIN-015 an entry and its lines are written in one transaction
  → backend/apps/finance/services/posting_service.py::delete_draft
  → DELETE /api/v1/finance/entries/{id}/   (drafts only)
  → frontend/src/app/(app)/finance/journal/
  → test_parity_drafts_are_not_held_in_a_shared_table

mks/application/controllers/Cashbook.php  (+ `cashbook` table)
  → FR-FIN-003 a cash book per cash/bank account
  → BR-FIN-020 balances are aggregated, never stored
  → backend/apps/finance/services/ledger_service.py::cash_book
  → GET /api/v1/finance/cash-book/?account=&date_from=&date_to=
  → frontend/src/app/(app)/finance/cash-book/
  → test_parity_the_cash_book_is_not_a_second_table

mks/application/views/admin/financialreport/trialbal.php  (1,400 lines)
  → FR-FIN-004 trial balance
  → BR-FIN-021 drafts never appear · BR-FIN-022 it must balance
  → backend/apps/finance/services/ledger_service.py::trial_balance
  → GET /api/v1/finance/trial-balance/?export=csv
  → frontend/src/app/(app)/finance/trial-balance/
  → test_parity_statements_are_derived_from_the_ledger

mks/application/controllers/admin/Incomestatement.php  (+ 951-line view)
  → FR-FIN-005 income statement and balance sheet
  → BR-FIN-023 signs follow the account's normal balance
  → backend/apps/finance/services/ledger_service.py::income_statement / balance_sheet
  → GET /api/v1/finance/income-statement/ · /balance-sheet/
  → frontend/src/app/(app)/finance/trial-balance/  (statements share the ledger)
  → test_a_balance_sheet_balances

mks/application/controllers/Bankreconciliation.php  (+ `bankrec`)
  → FR-FIN-006 reconcile a bank account to a statement
  → BR-FIN-030 inputs stored, difference derived · BR-FIN-033 zero to complete
  → backend/apps/finance/services/reconciliation_service.py
  → POST /api/v1/finance/reconciliations/{id}/clear/ · /complete/
  → (frontend page planned — API and service complete)
  → test_completing_is_refused_while_the_statement_is_out

mks/application/controllers/Bankreconciliation.php::bankrec_yrperiod
  → FR-FIN-007 close the books on a period
  → BR-FIN-013 nothing posts into a closed period
  → backend/apps/finance/services/posting_service.py::close_period
  → POST /api/v1/finance/periods/{id}/close/
  → frontend/src/services/finance.ts::closePeriod
  → test_nothing_posts_into_a_closed_period

(no legacy source — the ledger received nothing)
  → FR-FIN-008 billing activity posts to the ledger
  → BR-FIN-040/041/042
  → backend/apps/finance/services/billing_posting_service.py
  → PATCH /api/v1/finance/settings/  {"auto_post_billing": true}
  → GET   /api/v1/finance/gl-integrity/?export=csv
  → frontend/src/services/finance.ts::glIntegrity
  → test_the_receivable_control_equals_what_learners_owe
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-FIN-010** ★ | **There is no double entry.** `journal` has one row per posting with a single `debit`, a single `credit` and one `account varchar(200)`. No entry groups lines, so the schema *cannot express* "debits equal credits" — and `Jornal::index()` writes exactly one one-sided row, filling `$dr_cr` and setting the other side to `0.00` | **Deprecate** — `JournalEntry` + `JournalLine`, balance enforced before posting |
| **BR-FIN-040** ★ | **Nothing ever posts to the ledger.** `Studentfee` only *reads* `journal` and `cashbook`. The trial balance is rebuilt inside a 1,400-line view file by re-aggregating fee invoices, customer invoices, uniform sales, discounts and fines and hand-assigning each to a GL code. Ledger and operational data were unrelated sets of numbers | **Improve** — Billing posts automatically; a control-account check proves they agree |
| **BR-FIN-001** | `cashbook.debit/credit/balance varchar(100)`; `journal` the same; `glledger_account.balance_totals varchar(100)`; **`bankrec.cbb_dr varchar(10)`**, too short for an eight-figure balance | **Deprecate** — `NUMERIC(18,4)` |
| **BR-FIN-020** | `balance` stored on every row as `$debit - $credit` — the line's own signed amount, not a running total, and stale after any edit | **Deprecate** — computed on read |
| **BR-FIN-030** | `bankrec` stores **eight pre-computed `varchar(10)` columns** (`cbb_dr`…`diff_cr`). A stored result cannot be re-derived, and `diff_dr` could hold a non-zero string while the reconciliation was called done | **Deprecate** — inputs only; difference derived; zero required to complete |
| **BR-FIN-005** | Drafts in `cashbook_temp` / `journaltemp` — **no owning-user column**. `delete_temp()` runs `empty_table()`, wiping every user's work | **Deprecate** — a draft is a real entry with its own identity |
| **BR-FIN-014** | `Cashbook_model::add()` `UPDATE`s when an id is present, and controllers expose `delete($id)` — a signed-off trial balance could silently change | **Deprecate** — posted entries are immutable; corrections are reversals |
| **BR-FIN-013** | `bankrec_yrperiod` is a table of year strings with an `active` flag used only to fill a dropdown; nothing references it, so backdating into a finalised year was unrestricted | **Improve** — `FiscalPeriod` with a real close |
| **Joins** | `join('glledger_account', 'cashbook.account = glledger_account.name')` — the ledger joins to accounts **on a name**. Renaming an account detaches its history | **Deprecate** — foreign keys |
| **Chart** | Three fixed levels (`glaccount_types` → `glledger_account` → `glsub_account`) linked by name strings, with **no statement class** — no report could tell an asset from an expense without a hardcoded name list | **Deprecate** — `AccountType.account_class` + self-referencing `Account.parent` |
| **P0 permissions** | `Cashbook`, `Jornal`, `Bankreconciliation`, `Gl_accounts_types`, `Glledger_accounts`, `Glsub_accounts`, `Journal_accounts`, `Make_deposits` — **every one** gates on `hasPrivilege('class', …)`, the Academics class permission. A class teacher could edit the general ledger; the **Cashier could not open the Cash Book** | **Deprecate** — five own module codes; Cashier granted `finance.cashbook` |
| **Dead code** | `Jornal::index()` queries `bank_rates`, reads `$home_rate`/`$foreign_rate`… then does `$converted_amt = $debit;`. **The rate is fetched and never used**, and both `if` branches are otherwise identical | **Not carried forward** — the ledger is single-currency; conversion is pinned at receipt (module 8) |

### Not carried forward

| Legacy | Reason |
|---|---|
| `cashbook` as a separate table | The cash book is the ledger filtered to cash accounts |
| `cashbook.balance`, `journal.balance` | Running balances are computed |
| `cashbook_temp`, `journaltemp` | Global drafts with no owner |
| `bankrec.cbb_dr…diff_cr` (8 columns) | Stored results that cannot be re-derived |
| `cashbook.date_from` / `date_to` | Report filter parameters stored on the transaction row |
| `bankrec_yrperiod` | Replaced by `FiscalPeriod` with a real close |
| `glsub_account` | Folded into the `Account` tree |
| Rate lookup inside `Jornal` | Dead code — fetched, never used |
| `views/bankreconciliation/Bankrec_model12.php` | A model in the views directory, 48 DB calls |
| `undeposited_funds`, `transfered_funds` | Deferred with `Make_deposits` — see PROGRESS |

---

## Module 10 — Fixed Assets

Legacy source: `Asset.php` · `Assettypes.php` · `Book_depreciation.php` ·
`Depreciationmethods.php` · `Depreciationexpenses.php` · `Accummdeprec.php` ·
models `Asset_model`, `Assettypes_model`, `Book_depreciation_model`,
`Depreciationmethods_model`, `Depreciationexpenses_model`, `Accummdeprec_model` ·
views `fixedassetsreports/listing`, `fixedassetsreports/depreciation`.

Legacy tables: `assets` · `assettypes` · `depreciationmethods` ·
`book_depreciation` · `depreciationexpenses` · `accummdeprec`.

### ★ Blueprint correction — BR-FIN-006, Preserve → Deprecate

The Blueprint recorded depreciation as a *data-driven* design worth **preserving**
and marked the calculation site as **UNKNOWN-2**. This module located the site —
`Book_depreciation::calculate()` — and having read it, Preserve is wrong.

The decision is changed to **Deprecate**. Evidence, all from that one method:

| Finding | Detail |
|---|---|
| The method is never read | `dpmethod` is written onto the row, but nothing reads `depreciation_basis`, `percentage`, `no_of_years`, `total_units` or `initial_percentage`. Straight Line, Reducing Balance and Units of Production all produce an identical number — the data-driven table has **no effect at all** |
| The arithmetic is dimensionally incoherent | `$amount = ($purchasevalue - $residual_vale) / $days` is a **per-day** rate. Then `$currentperiod = $amount / 30` divides a daily rate by thirty; a monthly figure would multiply. `$currentyear = $currentperiod * 12` therefore yields the daily rate × 0.4 |
| The denominator is the wrong quantity | `$days` is the time **elapsed since purchase**, not the asset's useful life — so the charge shrinks the longer you leave it, and running the screen later makes the asset depreciate more slowly |
| Prior years is a copy | `$prioryears = $currentyear` |
| Two fields are hardcoded to zero | `$initial_allowance = 0` and `$impairements = 0`, despite `initial_percentage` existing in the methods table |
| No residual cap | `$nbv = $purchasevalue - ($currentyear * ($days/365))` ignores the residual value; net book value can go negative |
| Division by zero | `$days` is 0 whenever `startdate` equals `purchasedate` |
| Nothing supersedes | Each press inserts a new `book_depreciation` row, so the table fills with contradictory answers for the same asset with nothing marking which is current |

```
mks/application/controllers/Book_depreciation.php::calculate
  → FR-FAS-001 depreciate an asset over a period
  → BR-FAS-001 the basis determines the calculation
  → BR-FAS-002 never below residual · BR-FAS-003 starts at in-service date
  → BR-FAS-004 pro-rated by days
  → backend/apps/fixedassets/services/depreciation_service.py::charge_for
  → GET /api/v1/fixed-assets/runs/preview/
  → frontend/src/app/(app)/fixed-assets/depreciation/
  → test_parity_the_depreciation_basis_actually_changes_the_answer

mks/application/controllers/Book_depreciation.php  (one asset at a time)
  → FR-FAS-002 depreciate the whole register for a period, once
  → BR-FAS-007 a run covers the register · BR-FAS-006 accumulated is from posted runs
  → backend/apps/fixedassets/services/depreciation_service.py::create_run
  → POST /api/v1/fixed-assets/runs/
  → frontend/src/app/(app)/fixed-assets/depreciation/
  → test_parity_a_run_supersedes_rather_than_accumulating_answers

mks/application/controllers/Assettypes.php  (+ `assettypes.accum_dep`)
  → FR-FAS-003 post depreciation to the General Ledger
  → BR-FAS-008 one balanced entry per run
  → backend/apps/fixedassets/services/depreciation_service.py::post_run
  → POST /api/v1/fixed-assets/runs/{id}/post/
  → frontend/src/services/fixedassets.ts::postRun
  → test_parity_depreciation_posts_to_the_ledger

mks/application/controllers/Asset.php
  → FR-FAS-004 maintain an asset register
  → BR-FAS-010 codes from a sequence · BR-FAS-011 never hard-deleted
  → backend/apps/fixedassets/services/asset_service.py::register_asset
  → POST /api/v1/fixed-assets/assets/
  → frontend/src/features/fixedassets/register-asset-dialog.tsx
  → test_an_asset_is_soft_deleted_not_destroyed

mks/application/controllers/Asset.php::delete  (there is no disposal)
  → FR-FAS-005 dispose of an asset and recognise the gain or loss
  → BR-FAS-012 gain/loss against NBV · BR-FAS-013 stops depreciating
  → BR-FAS-014 the disposal posts to the ledger
  → backend/apps/fixedassets/services/asset_service.py::dispose_asset
  → POST /api/v1/fixed-assets/assets/{id}/dispose/
  → frontend/src/services/fixedassets.ts::disposeAsset
  → test_parity_disposal_exists_at_all

mks/application/views/fixedassetsreports/listing
  → FR-FAS-006 asset register with net book value
  → backend/apps/fixedassets/services/asset_service.py::register_report
  → GET /api/v1/fixed-assets/register/?export=csv
  → frontend/src/app/(app)/fixed-assets/register/
  → test_the_register_report_shows_net_book_value
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-FIN-006** ★ | The depreciation method is stored and never read; the arithmetic divides a per-day rate by thirty to get a "month"; the denominator is time elapsed since purchase | **Preserve → Deprecate** (Blueprint correction) |
| **BR-FAS-002** | No residual cap — net book value goes negative | **Improve** |
| **BR-FAS-003** | Depreciation runs from the purchase date; there is no in-service date at all | **Improve** — separate `in_service_date` |
| **BR-FIN-002** | `assets.purchase_price`, `.insured_value`, `.scrap_value`, `.replacement_cost`, `.base_cost` and every `book_depreciation` column are `varchar` | **Deprecate** — `NUMERIC(18,4)` |
| **Dates** | `purchase_date varchar(60)`, `replacement_date varchar(60)`, `date_captured varchar(60)` | **Deprecate** — `DateField` |
| **Relationships** | `asset_type`, `master_asset`, `department`, `employee`, `supplier` all `varchar` name strings; `assettypes.accum_dep` / `.dep_expenses` are GL account **names** | **Deprecate** — foreign keys |
| **Disposal** | There is none. `Asset::delete($id)` hard-deletes, taking cost and history with it | **Deprecate** — `AssetDisposal` with gain/loss and a ledger posting |
| **Stored derived values** | `book_depreciation.total`, `.prioryears`, `.currentyear`, `.currentperiod`, `.nbv` all stored as `varchar(100)` and recomputed each time | **Deprecate** — derived on read |
| **P0 permissions** | `Asset`, `Assettypes`, `Accummdeprec`, `Book_depreciation`, `Depreciationexpenses`, `Depreciationmethods` all gate on `hasPrivilege('class', …)` — the Academics class permission — and **`Asset::edit()` has no gate at all** | **Deprecate** — five own module codes |
| **Ledger** | Nothing posts. `assettypes` carries the account names as intent only | **Improve** — capitalisation, depreciation and disposal all post |

### A gap this build found and closed

Depreciation credits accumulated depreciation and disposal credits the asset
account. Both only make sense if the cost was **debited** there first. The first
implementation had no acquisition posting, so `test_a_disposal_removes_the_asset
_from_the_ledger_entirely` drove the asset account to −10,000. Fixed by
capitalising on registration (`Asset.acquisition_entry`), gated on the same
category wiring that governs the rest of the lifecycle.

### Not carried forward

| Legacy | Reason |
|---|---|
| `book_depreciation` as a table of answers | Replaced by `DepreciationRun` + `DepreciationCharge` |
| `book_depreciation.nbv`, `.total`, `.prioryears`, `.currentyear`, `.currentperiod` | Derived values stored as `varchar` |
| `assettypes.revaluation`, `.insurance`, `.tax_dep`, `.book_dep` | Four account-name columns nothing in the codebase references |
| `accummdeprec` and `depreciationexpenses` tables | Name lists standing in for GL accounts; now real FKs on the category |
| `assets.capex_order`, `.roll_over_relief`, `.asset_type2` | Unreferenced anywhere in the application |
| `residual_vale` | The legacy column's spelling |
| `NBV CALCULATION.php` | **UNKNOWN-1, resolved:** not code — a 15-line plain-text note with no `<?php` tag, saved into `controllers/`. The formula it records is correct straight-line depreciation and is *not* what `Book_depreciation::calculate()` implements |

---

## Module 11 — Customer / Supplier

Legacy source: `Customer.php` (463 lines) · `Supplier.php` (453 lines) · models
`Customer_model`, `Supplier_model` · views `customer/`, `supplier/`.

Legacy tables: `customer` · `customer_invoice` · `customer_statement` ·
`supplier` · `supplier_invoice` · `supplier_statement` · `tempsup_invoice`.

### ★ Two money defects, from one calculation written twice

The same line-total arithmetic exists in both controllers, and the two copies
drifted into **different bugs in opposite directions**.

| Controller | Code | Effect |
|---|---|---|
| `Customer::customer_invoice()` | `$total_discount = $price * ($discount/100);`<br>`$total_amount = $price - $total_discount;` | **Quantity is collected, stored, and never multiplied.** Ten units at 100 invoice as 100. The school **under-bills its customers** by a factor of the quantity |
| `Supplier::supplier_invoice()` | `$total_discount = ($price)*($discount/100);`<br>`$total_amount = ($quantity*$price) - $total_discount;` | **The discount comes off one unit, not the line.** Ten units at 100 less 10% comes to 990 instead of 900. The school **overstates what it owes suppliers** |

Both are replaced by one function, `invoicing_service.compute_line()`, used by
both directions and by the UI preview, with a database check constraint behind
it (`line_total = gross − discount_amount`).

```
mks/application/controllers/Customer.php::customer_invoice
mks/application/controllers/Supplier.php::supplier_invoice
  → FR-PTR-001 raise a trade invoice
  → BR-PTR-001 line total is (quantity x price) less a discount on that product
  → BR-PTR-002 an invoice has a header; its lines belong to it
  → backend/apps/partners/services/invoicing_service.py::compute_line
  → POST /api/v1/partners/invoices/ · POST /api/v1/partners/line-preview/
  → frontend/src/app/(app)/partners/invoices/
  → test_parity_the_customer_invoice_no_longer_ignores_quantity
  → test_parity_the_supplier_discount_applies_to_the_line

mks `customer` + `supplier` (two identical tables)
  → FR-PTR-002 one register for both directions
  → BR-PTR-021 one party, one record
  → backend/apps/partners/services/partner_service.py::create_partner
  → /api/v1/partners/partners/
  → frontend/src/app/(app)/partners/list/
  → test_parity_one_party_needs_only_one_record

mks/application/controllers/Customer.php::customer_statement
  → FR-PTR-003 a statement covering both directions
  → backend/apps/partners/services/invoicing_service.py::statement
  → GET /api/v1/partners/partners/{id}/statement/?export=csv
  → frontend/src/services/partners.ts::statement
  → test_parity_a_statement_covers_both_directions

mks/application/controllers/Customer.php::customer_receipt
  → FR-PTR-004 settle a trade invoice
  → BR-PTR-010 numbers from a sequence · BR-PTR-011/012 bounded allocation
  → backend/apps/partners/services/settlement_service.py
  → POST /api/v1/partners/settlements/
  → frontend/src/services/partners.ts::settle
  → test_settlement_numbers_come_from_a_sequence

mks/application/controllers/Supplier.php::delete_temp
  → FR-PTR-005 a draft invoice belongs to its author
  → backend/apps/partners/services/invoicing_service.py  (draft = a real invoice)
  → POST /api/v1/partners/invoices/ {"issue": false}
  → test_parity_drafts_are_not_held_in_a_shared_table

(no legacy source — nothing posted)
  → FR-PTR-006 trade invoices and settlements post to the ledger
  → BR-PTR-008 · BR-PTR-015
  → backend/apps/partners/services/invoicing_service.py::_post_invoice
  → frontend/src/app/(app)/partners/invoices/
  → test_parity_trade_invoices_post_to_the_ledger

(no legacy source — no due date existed)
  → FR-PTR-007 aged outstanding report
  → backend/apps/partners/services/invoicing_service.py::outstanding
  → GET /api/v1/partners/outstanding/?kind=&as_of=&export=csv
  → frontend/src/app/(app)/partners/invoices/
  → test_outstanding_ages_by_due_date
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-PTR-001a** ★ | `Customer::customer_invoice()` ignores quantity entirely — `$total_amount = $price - discount` | **Deprecate** — the school was under-billing customers |
| **BR-PTR-001b** ★ | `Supplier::supplier_invoice()` applies the discount to the unit price, not the line | **Deprecate** — the school was overstating payables |
| **BR-PTR-002** | No invoice header. Each row *is* a line, repeating `inv_date`, `inv_number`, `name` and `currency`, with nothing keeping the copies consistent | **Deprecate** — `PartnerInvoice` + `PartnerInvoiceLine` |
| **BR-PTR-003** | `$countStmt = count_all('customer_statement'); $seqStmt = $countStmt + 1;` — invoice numbers from a COUNT of a **different table** | **Deprecate** — a sequence |
| **BR-PTR-010** | Receipt numbers from `num_rows() + 1` | **Deprecate** — a sequence |
| **BR-FIN-003** | `quantity`, `price`, `discount`, `total_amount` all `varchar(100)`; `inv_date`, `date_created` `varchar(30)` | **Deprecate** — `NUMERIC(18,4)` and `DateField` |
| **BR-PTR-021** | `customer` and `supplier` are two tables with **identical columns**, so a party trading both ways exists twice with nothing linking the records — and has two half-statements | **Deprecate** — one `Partner` with role flags |
| **Name-string keys** | `customer_invoice.name varchar(200)` holds the customer's **name**; `gl_account varchar(100)` holds an account **name** | **Deprecate** — foreign keys |
| **BR-FIN-005** | `tempsup_invoice` — a global draft table with no owning user, cleared for everyone by `delete_temp()` running `empty_table()` | **Deprecate** — a draft is a real invoice |
| **No due date** | Nothing said when an invoice fell due, so no ageing was possible | **Improve** — `due_date` from the partner's terms, with an aged report |
| **P0 permissions** | Every method gates on `hasPrivilege('class', …)` — the Academics class permission — and `Customer::edit()` and `Supplier::edit()` have **no gate at all**. Write paths are gated on `can_view`, so anyone who could read could invoice | **Deprecate** — five own module codes |
| **Cross-wiring** | `Supplier::supplier_invoice()` increments uniform stock with `$itemcode = $this->input->post('account_name')` — the **GL account name** used as an item code | **Not carried forward** — stock belongs to Inventory, keyed on a real item |
| **Field-name typo** | The invoice array reads `post('descriptions')` while the statement array reads `post('description')` — two different form fields for one value, so the invoice and its statement line diverge | **Not carried forward** |
| **Ledger** | Nothing posts. `gl_account` is an account name on the row and no code acts on it | **Improve** — invoices and settlements both post |

### Not carried forward

| Legacy | Reason |
|---|---|
| `customer` / `supplier` as separate tables | One `Partner` with `is_customer` / `is_supplier` |
| `customer_statement` / `supplier_statement` | A statement is derived from invoices and settlements, not stored |
| `tempsup_invoice` | Global draft table with no owner |
| `supplier_invoice.warehouse`, `.originalqnty` | Stock fields on a finance document — Inventory's concern |
| `supplier_invoice.mv_expense` | Deferred to module 12 (MV Expenses) rather than carried as a name string |
| Stock movement inside invoicing | Keyed on the GL account name; belongs to Inventory |

---

## Module 12 — MV Expenses → Fleet + Cost Centres

Legacy source: `MV_expenses.php` (227 lines) · `Supplier_model::mv_expense_history_search()`,
`::mv_expense_history_TO_FROM()`, `::mv_expense_report_search()`,
`::mv_expense_report_TO_FROM()` · `Cashbook_model::select_vehicle()` · views
`mv_expense/mv_expense_history`, `mv_expense/mv_expense_report`.

Legacy tables: `vehicles` (real) · `cashbook.mv_expense varchar(100)` ·
`supplier_invoice.mv_expense varchar(100)`. **There is no `mv_expenses` table.**

### ★ Blueprint correction — module 12 is not a module

The Blueprint listed MV Expenses as roadmap module 12 with its own permission
code `partners.mv_expense` under Customers & Suppliers, flagged "confirm actual
meaning/scope from Blueprint before building". Confirmed: it is a **report over
a `varchar` tag**, not a module.

Building it as an entity would have reproduced the mistake at higher cost — the
next request to analyse spend by department, project or building would need a
fourth bespoke table and a fifth bespoke report. So the attribution became a
**ledger dimension**: `finance.CostCentre` on `JournalLine`. A vehicle is one
kind of cost centre; the MV expense report is that general report filtered to
vehicles.

Permissions moved out of `partners` into their own `fleet` and `costing` groups.
Filing vehicle spend under Customers & Suppliers would be permission borrowing —
the defect this rebuild exists to remove.

### The three defects in those two screens

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-FLT-003** ★ | **The "All" branch drops the filter entirely.** `mv_expense_history_TO_FROM($from,$to)` and `mv_expense_report_TO_FROM($from,$to)` both select from `cashbook` with only a date range — **no `mv_expense` condition**. Choosing "All vehicles" reported the entire cash book as motor-vehicle expense | **Deprecate** — "all" means all *attributed* spend |
| **Cross-wired parameter** | `mv_expense_report()` calls `mv_expense_report_search($gl_account, $from, $to)` and the model does `WHERE mv_expense = $gl_account` — the **GL-account filter applied to the vehicle column**. It matched nothing unless an account name happened to equal a vehicle number | **Deprecate** — account and cost centre are separate fields, each filtering itself |
| **String dates** | `cashbook.date` is `varchar(20)` and the query does `WHERE date >= '…'` — a lexical comparison, wrong for any format that is not ISO, and legacy writes several | **Deprecate** — `DateField` |

```
mks/application/controllers/MV_expenses.php::index
  → FR-FLT-001 what each vehicle cost over a period
  → BR-FLT-003 "all vehicles" is attributed spend, never the whole cash book
  → backend/apps/fleet/services/fleet_service.py::expense_summary
  → GET /api/v1/fleet/expenses/?vehicle=&date_from=&date_to=&export=csv
  → frontend/src/app/(app)/fleet/expenses/
  → test_parity_all_vehicles_does_not_return_the_whole_cash_book

mks `cashbook.mv_expense varchar(100)`
  → FR-FLT-002 attribute a cost to a vehicle by key
  → BR-FLT-002 never by number string
  → backend/apps/finance/models.py::CostCentre + JournalLine.cost_centre
  → POST /api/v1/finance/entries/  {"lines": [{"cost_centre": …}]}
  → test_parity_a_vehicle_is_referenced_by_key_not_by_number_string

mks `supplier_invoice.mv_expense varchar(100)`
  → FR-FLT-003 attribute a purchase invoice to a vehicle
  → backend/apps/partners/services/invoicing_service.py::_post_invoice
  → POST /api/v1/partners/invoices/  {"cost_centre": …}
  → test_a_supplier_invoice_can_be_attributed_to_a_vehicle

mks `vehicles` table
  → FR-FLT-004 maintain the fleet
  → BR-FLT-001 a vehicle owns a cost centre · BR-FLT-004 retired, never deleted
  → backend/apps/fleet/services/fleet_service.py::register_vehicle
  → /api/v1/fleet/vehicles/
  → frontend/src/app/(app)/fleet/vehicles/
  → test_registering_a_vehicle_creates_its_cost_centre

(no legacy source — the dimension did not exist)
  → FR-FLT-005 analyse spend by any dimension
  → backend/apps/finance/services/ledger_service.py::cost_centre_analysis
  → GET /api/v1/fleet/cost-centre-analysis/?kind=&export=csv
  → frontend/src/app/(app)/fleet/expenses/
  → test_parity_the_same_report_serves_any_dimension

(no legacy source — no readings existed)
  → FR-FLT-006 cost per kilometre
  → BR-FLT-005 an odometer never goes backwards
  → backend/apps/fleet/services/fleet_service.py::distance_travelled
  → /api/v1/fleet/readings/
  → test_parity_cost_per_kilometre_is_answerable
```

### Other legacy defects

| # | Legacy behaviour | Decision |
|---|---|---|
| **Name-string key** | `cashbook.mv_expense` and `supplier_invoice.mv_expense` hold the **vehicle number**, so renumbering a vehicle detached its entire expense history | **Deprecate** — FK to `CostCentre` |
| **Typed fields** | `vehicles.manufacture_year varchar(4)`, `driver_name varchar(50)`, `driver_licence varchar(50) DEFAULT 'None'` | **Improve** — an integer year and a `StaffProfile` FK |
| **P0 permissions** | Every method gates on `hasPrivilege('class', …)` — the Academics class permission | **Deprecate** — `fleet.*` and `costing.*` |
| **Debug output** | `echo "PLEASE NOTHING HAS BEEN SUBMITTED TO  FORM";` shipped to production, breaking the page layout; plus commented-out `//$data['print'] = "ITS PRINTING IN if statement";` | **Not carried forward** |
| **Copy-paste branches** | The if/else duplicates eight lines to change one model call, in both methods | **Not carried forward** |
| **No distance** | No odometer readings existed, so the report could say what a vehicle cost but never whether that was reasonable for the distance covered | **Improve** — `OdometerReading` and cost per kilometre |

### Not carried forward

| Legacy | Reason |
|---|---|
| `cashbook.mv_expense`, `supplier_invoice.mv_expense` | Replaced by a real ledger dimension |
| `MV_expenses.php` as a module | It is a report; the module is the fleet plus the dimension |
| `partners.mv_expense` permission | Moved to `fleet.expense` — vehicle spend is not a partner concern |
| `vehicles.driver_licence` / `driver_contact` | Belong to the driver, not the vehicle; the `StaffProfile` FK carries them |
| The `echo` and the commented-out debug lines | Debug output in a production controller |

---

## Module 13 — HR & Payroll

Legacy source: `admin/Payroll.php` (443 lines) · `admin/Leaverequest.php` ·
`admin/Leavetypes.php` · models `Payroll_model`, `Staff_model` · views
`admin/payroll/create`, `payslipview`, `payslippdf`.

Legacy tables: `staff_payroll` · `staff_payslip` · `staff_payslip_allowance` ·
`staff_leave_request` · `staff_leave_details` · `leave_types`.

### ★ The payslip is never calculated

`Payroll::payslip()`:

```php
$basic           = $this->input->post("basic");
$total_allowance = $this->input->post("total_allowance");
$total_deduction = $this->input->post("total_deduction");
$net_salary      = $this->input->post("net_salary");
$tax             = $this->input->post("tax");
```

`net_salary` appears **three times in the entire controller** — read from POST,
validated as `trim|required`, written to the database. The server never computes
it, never checks it, and would never detect a wrong one. The arithmetic lived in
the browser, so anyone who could reach the endpoint could pay themselves any
amount. The allowance and deduction rows are written *after* the totals, in a
loop with no transaction, and nothing reconciles the two.

This is a money-integrity defect and an authorisation defect at once, and it is
the most serious single finding in the audit.

```
mks/application/controllers/admin/Payroll.php::payslip
  → FR-PAY-001 compute a payslip
  → BR-PAY-001 net pay is computed, never supplied
  → BR-PAY-003 the lines must sum to the totals
  → backend/apps/payroll/services/payroll_service.py::calculate
  → POST /api/v1/payroll/runs/{id}/generate/   (no payslip create route exists)
  → frontend/src/app/(app)/payroll/runs/
  → test_parity_net_pay_is_never_supplied_by_a_caller

mks `staff_payslip.basic/total_allowance/total_deduction/net_salary int(11)`
  → FR-PAY-002 payroll has cents
  → BR-PAY-002
  → backend/apps/payroll/models.py::Payslip  (MoneyField, NUMERIC(18,4))
  → test_parity_payroll_money_is_decimal_not_int

mks/application/controllers/admin/Payroll.php  `'leave_deduction' => '0'`
  → FR-PAY-003 unpaid leave reduces pay
  → BR-PAY-005
  → backend/apps/payroll/services/payroll_service.py::unpaid_leave_days
  → test_parity_leave_is_actually_deducted

mks `staff_payroll` (one mutable row per employee)
  → FR-PAY-004 a pay rise must not rewrite history
  → BR-PAY-008 the structure in force on the pay date is used
  → backend/apps/payroll/services/payroll_service.py::structure_for
  → /api/v1/payroll/structures/
  → test_parity_a_pay_rise_does_not_rewrite_history

mks `staff_payslip.month varchar(200)` + `year varchar(200)`
  → FR-PAY-005 a pay period is a date range
  → backend/apps/payroll/models.py::PayrollRun
  → /api/v1/payroll/runs/
  → test_parity_a_pay_period_is_a_date_range

(no legacy source — there was no approval step)
  → FR-PAY-006 preparing and authorising pay are separate acts
  → BR-PAY-009 an approved run is immutable · BR-PAY-010 payroll posts
  → backend/apps/payroll/services/payroll_service.py::approve_run, mark_paid
  → POST /api/v1/payroll/runs/{id}/approve/ · /pay/
  → test_parity_preparing_and_authorising_pay_are_separate

mks/application/controllers/admin/Leaverequest.php
  → FR-PAY-007 leave requests, entitlements and balances
  → BR-LVE-001…005
  → backend/apps/payroll/services/leave_service.py
  → /api/v1/payroll/leave-requests/ · /balances/
  → test_parity_leave_days_can_be_halves
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-PAY-001** ★ | **The payslip is never calculated.** Every figure is read off the request and stored | **Deprecate** — computed server-side; no create route exists |
| **BR-PAY-002** ★ | `staff_payroll.basic_salary int(11)`, and `staff_payslip.basic`, `.total_allowance`, `.total_deduction`, `.leave_deduction`, `.net_salary` all `int(11)`. **Payroll has no cents.** `tax varchar(200)` | **Deprecate** — `NUMERIC(18,4)` |
| **BR-PAY-005** ★ | `'leave_deduction' => '0'` hardcoded in the insert. The form posts `$leave_deduction`, which is never used, and `create()` counts leave days that nothing consumes | **Deprecate** — unpaid leave is deducted, pro-rated over working days |
| **Authorisation** ★ | **Three permission checks are commented out**: `Payroll::create()`, `Leaverequest::leaveRecord()`, `Leaverequest::addLeave()`. Generating payroll is unauthorised | **Deprecate** — six module codes, all enforced |
| **Permission borrowing** | `payslipView()` gates on `staff`, not `staff_payroll` | **Deprecate** |
| **Validation** | Only `net_salary` is validated, and only as `trim|required` — not numeric. `"abc"` stores as 0 under `int(11)` | **Deprecate** — nothing is accepted at all |
| **BR-PAY-004** | The period is `month varchar(200)` + `year varchar(200)`, so payslips cannot be ordered or compared by period | **Deprecate** — a date range |
| **BR-PAY-008** | One mutable `staff_payroll` row per employee: a pay rise rewrote the basis of every past payslip | **Improve** — dated structures, superseded not edited |
| **Atomicity** | Allowance and deduction rows inserted in a loop with no transaction — a failure part-way leaves a payslip with some of its lines | **Improve** |
| **No approval** | A payslip existed the moment the form was submitted; there was nothing to approve and nothing to post | **Improve** — draft → approved → paid, with two ledger postings |
| **BR-LVE-001** | `staff_leave_request.leave_days int(11)` — whole days only | **Deprecate** — decimal, so half-days work |
| **BR-LVE-005** | `applied_by varchar(200)` is a name string; nothing at all records who approved | **Deprecate** — both are users |
| **Types** | `staff_leave_details.alloted_leave varchar(100)`; `leave_types.is_active varchar(50)`; `staff_leave_request.status varchar(100)` | **Deprecate** — decimal, boolean, constrained choice |
| **Overlaps** | Nothing stopped one person being on two kinds of leave at once, which made any balance meaningless | **Improve** |

### Not carried forward

| Legacy | Reason |
|---|---|
| `staff_payslip` as a writable endpoint | Payslips are generated, never posted |
| `tax varchar(200)` | Tax is a deduction component like any other, computed on a basis |
| `staff_payroll.pay_scale` / `.grade` as `varchar` with `is_active varchar(50)` | Replaced by dated `SalaryStructure` with a typed `pay_grade` |
| The `$name` and `$leave_deduction` POST variables | Read and never used |
| `staff_leave_details` | Replaced by `LeaveAllocation` with a real year and decimal days |

---

## Module 14 — Library

Legacy source: `admin/Book.php` (137 lines) · `admin/Member.php` (277 lines) ·
`user/Book.php` · models `Book_model`, `Bookissue_model`,
`Librarymember_model`, `Librarymanagement_model` · views `admin/librarian/issue`.

Legacy tables: `books` · `book_issues` · **`libarary_members`** *(misspelled in
production)*.

### ★ `return_date` means two different things

`Member::issue()` writes the **due date** into `book_issues.return_date`:

```php
'return_date' => date('Y-m-d', $this->customlib->datetostrtotime($this->input->post('return_date'))),
'issue_date'  => date('Y-m-d'),
```

`Member::bookreturn()` then overwrites the same column with the **actual return
date**:

```php
$data = array('id' => $id, 'return_date' => $date, 'is_returned' => 1);
```

One column, two meanings, and the first destroyed by the second. The moment a
book came back, the date it had been due was gone — so nothing could say whether
it was late, by how much, or how often a borrower is late. **There are no fine
fields anywhere in the schema**, which follows directly: overdue could not be
computed, so it was never charged.

```
mks/application/controllers/admin/Member.php::issue + ::bookreturn
  → FR-LIB-001 lend and take back a book
  → BR-LIB-001 due date and return date are separate fields
  → BR-LIB-005 overdue is computed from the due date
  → backend/apps/library/services/library_service.py::issue_book, return_book
  → POST /api/v1/library/loans/ · POST /api/v1/library/loans/{id}/return/
  → frontend/src/app/(app)/library/loans/
  → test_parity_due_date_and_return_date_are_separate_fields
  → test_parity_lateness_survives_the_return

mks `books.available varchar(10)` beside `books.qty`
  → FR-LIB-002 availability
  → BR-LIB-002 derived from copies less outstanding loans
  → backend/apps/library/services/library_service.py::copies_available
  → GET /api/v1/library/catalogue/?export=csv
  → frontend/src/app/(app)/library/catalogue/
  → test_parity_availability_is_derived_not_stored

mks `libarary_members.member_type varchar(50)` + `member_id int(11)`
  → FR-LIB-003 membership
  → BR-LIB-004 a member is a learner or a staff member, exactly one
  → backend/apps/library/models.py::LibraryMember
  → /api/v1/library/members/
  → test_parity_a_member_is_not_a_polymorphic_string

(no legacy source — fines did not exist)
  → FR-LIB-004 overdue fines
  → backend/apps/library/services/library_service.py::fine_for
  → GET /api/v1/library/overdue/?as_of=&export=csv
  → frontend/src/app/(app)/library/loans/
  → test_parity_fines_exist_at_all

(no legacy source — there was no limit)
  → FR-LIB-005 a borrowing limit
  → BR-LIB-003
  → backend/apps/library/services/library_service.py::issue_book
  → test_parity_a_borrowing_limit_exists

(no legacy source — no notion of a lost book)
  → FR-LIB-006 write a copy off at cost
  → backend/apps/library/services/library_service.py::mark_lost
  → POST /api/v1/library/loans/{id}/lost/
  → test_parity_a_lost_book_closes_its_loan
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-LIB-001** ★ | `return_date` holds the **due date** on issue and is **overwritten with the actual return date** on return. Lateness becomes unknowable the moment a book comes back | **Deprecate** — `due_on` and `returned_on` are separate fields |
| **Fines** ★ | There are **no fine fields anywhere** — a direct consequence of the above | **Improve** — computed on return, waivable, capped |
| **Authorisation** ★ | `Member::bookreturn()` has **no permission check at all** — any authenticated user can mark any loan returned | **Deprecate** — `library.issue`, with `approve` for waiving a fine |
| **Permission on a write** | `Member::issue()` gates a *write* on `can_view` | **Deprecate** |
| **SQL injection** | `Bookissue_model::getAvailQuantity()` and `::checkAvailQuantity()` interpolate straight into SQL: `WHERE books.id=$id` | **Deprecate** — an ORM aggregate |
| **BR-LIB-002** | `books.available varchar(10) DEFAULT 'yes'` sits beside `books.qty` with nothing keeping them in step | **Deprecate** — derived |
| **Redundant flag** | `book_issues.is_returned int(11)` duplicates what the return date already says, and can disagree with it | **Deprecate** — `returned_on IS NULL` is the definition |
| **BR-FIN-004** | `books.perunitcost float(10,2)` | **Deprecate** — `NUMERIC(18,4)` |
| **Types** | `books.is_active varchar(255) DEFAULT 'no'` — a boolean in a 255-character column, defaulting to *inactive*; `books.updated_at varchar(100)` beside a real `created_at timestamp` | **Deprecate** |
| **BR-LIB-004** | `libarary_members` (misspelled) holds `member_type varchar(50)` + `member_id int(11)` — a polymorphic key into two tables that no foreign key can protect | **Deprecate** — two nullable keys with a check constraint |
| **No limit** | Nothing capped how many books a member could hold | **Improve** — a per-member `borrowing_limit` |
| **No lost-book handling** | A copy never returned counted as out forever, permanently understating availability | **Improve** — `mark_lost` charges cost and closes the loan |

### Not carried forward

| Legacy | Reason |
|---|---|
| `book_issues.return_date` | One column with two meanings |
| `book_issues.is_returned` | Duplicates the return date |
| `books.available` | Duplicates copies less loans |
| `libarary_members.member_type` / `.member_id` | A polymorphic string key |
| The `books` / `book_issues` raw-SQL availability queries | Injection, replaced by an aggregate |

---

## Module 15 — Inventory

Legacy source: `admin/Issueitem.php` (133 lines) · `admin/Item.php` ·
`admin/Itemcategory.php` · `admin/Itemstock.php` · `admin/Itemstore.php` ·
`admin/Itemsupplier.php` · `Inventoryreport.php` · model `Itemissue_model`.

Legacy tables: `item_category` · `item_store` · `item_supplier` · `item_stock` ·
`item_issue`.

### ★ `is_returned` means the opposite of its name, at both ends

`item_issue.is_returned int(2) NOT NULL DEFAULT '1'`, and `Issueitem::add()`
never sets it — so **every item issued is born flagged as returned**. Then
`Issueitem::returnItem()`:

```php
$data = array('id' => $issue_id, 'is_returned' => 0, 'return_date' => date('Y-m-d'));
```

…sets it to **0**, the value meaning *not* returned. **The flag is inverted in
both directions**, so nothing in the system can say what is actually out.

### ★ A stock movement's direction is a character

`item_stock.symbol varchar(10) DEFAULT '+'`. The direction of a movement is a
plus or minus sign stored as text, alongside a positive `quantity`. Stock on hand
depends on parsing that character, and a typo silently reverses a movement.

```
mks/application/controllers/admin/Issueitem.php::add + ::returnItem
  → FR-INV-001 issue stock and take it back
  → BR-INV-004 "still out" is derived, not flagged
  → BR-INV-005 due date and return date are separate fields
  → backend/apps/inventory/services/stock_service.py::issue_item, return_item
  → POST /api/v1/inventory/issues/ · POST /api/v1/inventory/issues/{id}/return/
  → frontend/src/app/(app)/inventory/issues/
  → test_parity_there_is_no_inverted_return_flag

mks `item_stock.symbol varchar(10)`
  → FR-INV-002 record a stock movement
  → BR-INV-001 direction comes from the kind
  → BR-INV-002 stock on hand is the sum of signed movements
  → backend/apps/inventory/models.py::MovementKind, stock_service.stock_on_hand
  → GET /api/v1/inventory/stock/?export=csv
  → frontend/src/app/(app)/inventory/stock/
  → test_parity_a_movement_direction_is_not_a_character

mks/application/controllers/admin/Issueitem.php::add  (stock untouched)
  → FR-INV-003 issuing removes the stock
  → BR-INV-007 the issue and its movement are written together
  → backend/apps/inventory/services/stock_service.py::issue_item
  → test_parity_issuing_moves_the_stock

(no legacy source — no cost existed)
  → FR-INV-004 value the holding
  → backend/apps/inventory/services/stock_service.py::stock_report
  → GET /api/v1/inventory/stock/
  → test_parity_inventory_can_be_valued

(no legacy source — no reorder level existed)
  → FR-INV-005 flag what needs reordering
  → GET /api/v1/inventory/stock/?low=true
  → test_the_reorder_report_flags_what_is_low

mks `item_supplier` (a third supplier table)
  → FR-INV-006 who supplied it
  → backend/apps/inventory/models.py::StockMovement.supplier → partners.Partner
  → test_parity_the_supplier_is_the_one_party_register
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-INV-004** ★ | `is_returned int(2) DEFAULT '1'` is never set on issue, so every issue is born "returned"; `returnItem()` sets it to `0`, meaning "not returned". **Inverted at both ends** | **Deprecate** — no flag; `quantity − returned_quantity` is the definition |
| **BR-INV-001** ★ | `item_stock.symbol varchar(10) DEFAULT '+'` — a movement's direction is a character | **Deprecate** — direction is a property of the typed `kind` |
| **BR-INV-007** | `Issueitem::add()` writes the issue row and **leaves `item_stock` alone entirely** — the stock ledger never learns anything went out | **Improve** — the issue and its movement are one transaction |
| **Authorisation** ★ | `Issueitem` has **one permission check across seven methods**. `create()`, `add()`, `delete()`, `getUser()` and `returnItem()` have none — anyone authenticated could issue or return stock | **Deprecate** — five module codes; adjusting needs `approve` |
| **BR-INV-005** | `returnItem()` overwrites `return_date`, which held the **due date** from the issue form | **Deprecate** — `due_on` and `returned_on` are separate |
| **BR-INV-003** | Nothing stops stock going negative | **Improve** — refused, under a row lock |
| **Valuation** | **No cost anywhere on `item_stock`** — a school could not say what its storerooms were worth | **Improve** — `unit_cost` on the item and on each movement |
| **Reorder** | No reorder level, so running out was discovered at the shelf | **Improve** — `reorder_level` and a report |
| **Name keys** | `item_issue.issue_to`, `.issue_from`, `.received_by`, `.issue_by` are `varchar(100)` name strings | **Deprecate** — foreign keys |
| **Third supplier table** | `item_supplier`, after `supplier` and the uniform supplier | **Deprecate** — reuses `partners.Partner` from module 11 |
| **Types** | `item_category.is_active varchar(255)`, `item_stock.is_active varchar(10)`, `item_issue.is_active varchar(10)`; `item_category.updated_at varchar(50)` beside a real `created_at timestamp` | **Deprecate** |
| **Adjustments** | Either direction, with nothing recorded but a symbol | **Improve** — a reason is required and it is an `approve` action |

### Not carried forward

| Legacy | Reason |
|---|---|
| `item_issue.is_returned` | Inverted at both ends; replaced by counted quantities |
| `item_stock.symbol` | Direction as a character |
| `item_issue.return_date` | One column holding the due date, then the return date |
| `item_supplier` | A third party register |
| `item_stock.attachment` | A file path on a stock row, referenced nowhere in the application |

---

## Module 16 — Uniforms

### ★ The customer's change is the unit price minus a literal zero

`Uniformpos::index()`:

```php
$customer_change = $sellingprice - 0;
...
'balance'  => $customer_change,
'amount'   => $amountpaid,
'payment'  => 0,
```

Three defects in four lines. `balance` is the selling price of **one** unit —
neither change due nor an outstanding balance, and blind to both the quantity
and what was handed over. `amount` is whatever the form posted, because
`quantity × sellingprice` happens **nowhere** in the POS. And `payment` is
hardcoded to `0` despite the form loading a payment-method picker.

```
mks/application/controllers/Uniformpos.php::index  ($customer_change)
  → FR-UNI-001 sell a uniform at the counter
  → BR-UNI-001 a line total is (quantity x price) less its discount
  → BR-UNI-002 a sale total is the sum of its lines
  → BR-UNI-003 change is what was tendered less what is owed
  → backend/apps/uniforms/services/pos_service.py::compute_line, recalculate
  → backend/apps/uniforms/models.py::UniformSale.change_due, .balance
  → POST /api/v1/uniforms/sales/{id}/complete/
  → frontend/src/app/(app)/uniforms/pos/
  → test_parity_change_is_not_the_unit_price
  → test_parity_the_total_is_computed

mks/application/controllers/Uniformpos.php::index  ('payment' => 0)
  → FR-UNI-002 record how the customer paid
  → backend/apps/uniforms/models.py::UniformSale.payment_method
  → test_parity_the_payment_method_is_not_hardcoded

mks/application/controllers/Uniformpos.php::index  ($leftquantity)
  → FR-UNI-003 a sale cannot exceed the stock held
  → BR-UNI-004 stock is checked before a line is accepted
  → BR-UNI-005 selling moves the stock, in the same transaction
  → backend/apps/uniforms/services/pos_service.py::add_line, complete_sale
  → backend/apps/inventory/services/stock_service.py::record_movement
  → test_parity_stock_cannot_go_negative
  → test_parity_the_sale_and_the_stock_move_together
  → test_parity_on_hand_is_derived_not_stored

mks `unif_stock_mvmnt` (every outbound movement written twice)
  → FR-UNI-012 one line, one stock movement
  → backend/apps/inventory/services/stock_service.py::record_movement
  → test_parity_a_movement_is_written_once

mks `uniformitem` (quantity/originalqnty varchar(200), six group/value pairs)
  → FR-UNI-004 keep a catalogue of what the shop sells
  → BR-UNI-009 a variant's stock is its inventory item's stock
  → BR-UNI-010 attributes are fields, not group/value text pairs
  → backend/apps/uniforms/models.py::UniformProduct, UniformVariant
  → backend/apps/uniforms/services/catalogue_service.py::create_variant
  → GET/POST /api/v1/uniforms/variants/
  → frontend/src/app/(app)/uniforms/catalogue/
  → test_parity_there_is_one_stock_system
  → test_parity_attributes_are_fields_not_eav

mks/application/controllers/Unifstocklevel.php + `unif_stock_level`
  → FR-UNI-005 what the shop holds, at cost and at retail
  → backend/apps/uniforms/services/catalogue_service.py::stock_levels
  → GET /api/v1/uniforms/stock/?export=csv
  → frontend/src/app/(app)/uniforms/stock/
  → test_parity_there_is_one_stock_system

mks/application/controllers/Uniformreceipting.php + `unifreceipting`
  → FR-UNI-006 receive money against a learner's uniform account
  → BR-UNI-007 an unpaid sale sits on the learner's account
  → backend/apps/uniforms/services/pos_service.py::receive_payment, allocate
  → POST /api/v1/uniforms/payments/
  → frontend/src/app/(app)/uniforms/accounts/
  → test_parity_a_receipt_says_what_it_settled

mks/application/controllers/Uniformstatement.php + `uniformstatement`
  → FR-UNI-007 a learner's uniform statement
  → backend/apps/uniforms/services/pos_service.py::statement
  → GET /api/v1/uniforms/statement/?learner=&export=csv
  → frontend/src/app/(app)/uniforms/accounts/
  → test_parity_money_has_four_decimal_places

(no legacy source — the shop never posted to the ledger)
  → FR-UNI-008 uniform revenue and cost of sales reach the general ledger
  → BR-UNI-008 Dr Cash/AR, Cr Uniform Sales; Dr COGS, Cr Inventory
  → backend/apps/uniforms/services/pos_service.py::_post_sale, _post_payment
  → test_parity_the_shop_reaches_the_ledger

(no legacy source — no sale line carried a cost)
  → FR-UNI-009 what the shop sold and what it made on it
  → backend/apps/uniforms/services/pos_service.py::sales_report
  → GET /api/v1/uniforms/sales-report/?export=csv
  → test_the_sales_report_shows_the_margin

mks `uniformpostemp` / `unifreceipttemp` (global, unowned drafts)
  → FR-UNI-010 a draft sale belongs to whoever opened it
  → BR-FIN-005 no shared temp table
  → backend/apps/uniforms/models.py::UniformSale.status = draft, .sold_by
  → test_parity_the_draft_and_the_real_thing_agree

(no legacy source — a completed sale could only be edited or deleted)
  → FR-UNI-011 void a completed sale
  → BR-UNI-006 a completed sale is voided, never edited
  → backend/apps/uniforms/services/pos_service.py::void_sale
  → POST /api/v1/uniforms/sales/{id}/void/   (an `approve` action)
  → test_voiding_puts_the_stock_back, test_voiding_reverses_the_ledger
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-UNI-003** ★ | `$customer_change = $sellingprice - 0;` stored as `balance` — the price of one unit, ignoring quantity and what was tendered | **Deprecate** — `change_due` is `tendered − total`; `balance` is `total − paid` |
| **BR-UNI-002** ★ | `'amount' => $amountpaid` — **the sale total is never computed**; `quantity × sellingprice` appears nowhere in the POS | **Deprecate** — the total is the sum of the lines, and no client can post it |
| **Payment method** ★ | `'payment' => 0` hardcoded, despite the form loading a picker and `add()` reading `post('payment')` | **Deprecate** — the method is recorded and drives which account is debited |
| **BR-UNI-004** ★ | `$leftquantity = $quantity2 - $quantityuser;` written straight back with no guard — overselling stored a negative | **Deprecate** — refused against the real ledger, under a row lock |
| **BR-UNI-005** | The sale insert and the stock update were two unguarded statements | **Improve** — one transaction; a failed sale writes neither |
| **Double-written movements** ★ | `unif_stock_mvmnt` holds every **outbound** movement twice — the same sale and quantity, differing only in how `balance varchar(255)` was formatted (`'-38.00'` and `'-38'`). The one inbound row in the live data is written once | **Deprecate** — one line, one movement |
| **Negative in production** ★ | **19 rows of the live `unif_stock_level` are negative**, down to `-85`, and `unif_stock_mgnt` carries the matching negative `total_cost_price` and `profit_loss`. The missing stock guard is not hypothetical | **Deprecate** — refused before the line is accepted |
| **Denormalised on-hand** | `unif_stock_level.qnty_on_hand int(200)` is a stored figure nothing forces to agree with `unif_stock_mvmnt` | **Deprecate** — on hand is summed from movements |
| **Money as an integer** | `uniformposrec.amount`, `.balance`, `.total_amount`, `.discount` are `int(25)`; `unif_stock_mgnt.profit_loss` is `int(255)`. With `varchar` and `decimal(10,0)`, that is **three different ways of storing money**, none able to hold a cent | **Deprecate** — `NUMERIC(18,4)` |
| **Reserved word** | `uniform_values` has a column named `values`, beside one named `groups` | **Deprecate** |
| **Authorisation** ★ | **24 of 36 permission checks borrow another module's code** — 18 on Academics `class`, 4 on `section`, 2 on `types`. The sale itself sits inside `index()`, gated on `can_view` | **Deprecate** — five uniform codes, actually checked; selling is `change`, voiding is `approve` |
| **Money scale** | `uniformstatement.debit/credit/balance decimal(10,0)`, `unifreceipting.amount decimal(11,0)`, `.total_amount decimal(10,0)` — **no cents** | **Deprecate** — `NUMERIC(18,4)` throughout |
| **Money as text** | `uniformitem.costprice/sellingprice/quantity varchar(200)`; `uniformpos.amount/balance varchar(255)` | **Deprecate** |
| **Draft mismatch** | `uniformpostemp` carries `discount` and `cost` columns `uniformpos` lacks, so **committing a draft loses both**; `unifreceipttemp.total_amount int(11)` vs `unifreceipting.total_amount decimal(10,0)` | **Deprecate** — a draft is the same row as the sale |
| **BR-FIN-005** | `uniformpostemp` / `unifreceipttemp` are global, with no owning user | **Deprecate** — a draft has `sold_by` |
| **BR-UNI-010** | `uniformitem` is a hand-rolled EAV: six `varchar` group/value pairs for size, style, colour and gender | **Deprecate** — real fields, with a constrained gender |
| **BR-UNI-009** | `uniformitem` conflates the catalogue with its stock (`quantity`, `originalqnty`) — a parallel system `item_stock` knew nothing about | **Deprecate** — a variant *is* an `inventory.Item` |
| **Ledger** | The shop posted nothing: its takings never reached the general ledger | **Improve** — every sale and receipt posts (BR-UNI-008) |
| **Margin** | No cost on any sale line, so the shop's margin was unknowable | **Improve** — `unit_cost` copied onto each line; a sales report shows it |
| **Repricing** | A past sale was rendered from the *current* `sellingprice`, so a price change silently restated history | **Improve** — `unit_price` copied at the time of sale |
| **Deletion** | Deleting a `uniformitem` row left past sales referring to nothing | **Improve** — variants are deactivated; sales are soft-deleted |
| **Dead columns** | `uniformpos.negativequantity`, `uniformitem.studentid` — a *student id on a catalogue item* — referenced nowhere | **Deprecate** |
| **Types** | `created_at varchar(200)` across the uniform tables; latin1 charset | **Deprecate** |

### Not carried forward

| Legacy | Reason |
|---|---|
| `uniformpos.balance` | The unit price minus zero; two real fields replace it |
| `uniformpos.negativequantity` | Referenced nowhere |
| `uniformitem.studentid` | A student id on a catalogue row |
| `uniformitem.quantity` / `.originalqnty` | A second stock system; stock is `inventory.Item` |
| `uniformitem.group1..3` / `value1..3` | Hand-rolled EAV |
| `uniformpostemp`, `unifreceipttemp`, `uniformpostemprec` | Global, unowned, and typed differently from the real tables |
| `unif_stock_level`, `unif_stock_mgnt`, `unif_stock_mvmnt` | A parallel stock system, double-writing its movements and holding a denormalised on-hand that went negative in production; `inventory` from module 15 replaces all three |
| `uniform_summary` (a view) | `decimal(46,0)` / `decimal(65,0)` — a summary that cannot express a cent |

---

## Module 17 — Dormitory

### ★ The boarder roll has no permission check, and its scoping is commented out

`admin/Hostelroom.php` has four `hasPrivilege` calls across eight methods. The
two without one are `studenthosteldetails()` and `printHostelReport()` — the
screens that list every boarder's **name, admission number, mobile number and
guardian's phone number**. In both, the class-teacher narrowing is commented
out:

```php
//    if(($userdata["role_id"] == 2) && ($userdata["class_teacher"] == "yes")){
// $data["classlist"] =   $this->customlib->getClassbyteacher($userdata["id"]);
    if (!empty($data["classlist"])) {
        foreach ($data["classlist"] as $ckey => $cvalue) {
            $carray[] = $cvalue["id"];
        }
    }
// }
```

…while `$carray` is still built from `$this->class_model->get()` — *every* class
— and handed to `studentHostelDetails($carray)`. The guard that would narrow the
roll is disabled, and the method that would refuse the request does not exist.

### ★ The module is duplicated four ways, with authorisation removed from three

| Controller | Base class | `hasPrivilege` | Methods |
|---|---|---|---|
| `admin/Hostel` | `Admin_Controller` | 4 | 5 |
| `admin/Hostelroom` | `Admin_Controller` | 4 | 8 |
| `admin/Roomtype` | `Admin_Controller` | 4 | 5 |
| `user/Hostel` | **`CI_Controller`** | **0** | 5 |
| `user/Hostelroom` | `Student_Controller` | **0** | 5 |
| `parent/Hostel` | `Parent_Controller` | **0** | 5 |
| `parent/Hostelroom` | `Parent_Controller` | **0** | 2 |

**17 of 35 methods have no permission check.** `user/Hostel.php` extends bare
`CI_Controller` rather than a session-checked base, so it requires **no login at
all** — and exposes `create()`, `edit()` and `delete()`. It still redirects to
`admin/hostel/index`, still loads `admin/hostel/createhostel`, and still carries
`$data['title'] = 'Add Library';`: these are the admin controller with the four
guards deleted. The Blueprint recorded `user/Hostel.php`; the `parent/` pair was
found on this pass.

```
mks/application/controllers/admin/Hostelroom.php::studenthosteldetails
mks/application/controllers/admin/Hostelroom.php::printHostelReport
  → FR-DRM-001 who is boarding
  → BR-DRM-007 the roll is permissioned, and narrowed for a class teacher
  → IMP-P0-01 every module gets its own permission codes
  → backend/apps/dormitory/services/allocation_service.py::boarder_roll
  → backend/apps/dormitory/views.py::BoarderRollView (dormitory.report)
  → GET /api/v1/dormitory/roll/?mine=true&export=csv
  → frontend/src/app/(app)/dormitory/roll/
  → test_parity_the_boarder_roll_needs_a_permission
  → test_parity_the_class_teacher_narrowing_is_applied

mks/application/controllers/user/Hostel.php  (extends CI_Controller, 0 checks)
mks/application/controllers/parent/Hostel.php  (0 checks)
mks/application/controllers/user/Hostelroom.php  (0 checks)
mks/application/controllers/parent/Hostelroom.php  (0 checks)
  → FR-DRM-002 one hostel endpoint, behind one permission
  → backend/apps/dormitory/views.py::HostelViewSet, RoomViewSet
  → frontend/src/app/(app)/dormitory/hostels/
  → test_parity_there_is_one_hostel_endpoint_and_it_needs_a_login
  → test_parity_a_learner_cannot_manage_rooms

mks `students.hostel_room_id int(11) NOT NULL`
  → FR-DRM-003 a learner occupies a bed between two dates
  → BR-DRM-002 a learner has at most one current bed
  → BR-DRM-004 vacating records a date; it does not delete the allocation
  → backend/apps/dormitory/models.py::RoomAllocation
  → backend/apps/dormitory/services/allocation_service.py::allocate, vacate
  → POST /api/v1/dormitory/allocations/ · POST .../{id}/vacate/
  → frontend/src/app/(app)/dormitory/allocations/
  → test_parity_allocation_is_a_record_not_a_column
  → test_parity_a_day_scholar_has_no_dangling_room

mks `students.hostel_room_id` (overwritten on every move)
  → FR-DRM-004 move a learner between beds, keeping the old stay
  → BR-DRM-005 the old bed is vacated and the new one taken together
  → backend/apps/dormitory/services/allocation_service.py::transfer
  → POST /api/v1/dormitory/allocations/transfer/
  → test_transferring_moves_the_learner
  → test_a_learner_keeps_a_bed_history

mks `hostel_rooms.no_of_bed` / `hostel.intake`  (captured, never read)
  → FR-DRM-005 a room and a house have real limits
  → BR-DRM-001 a room cannot hold more learners than it has beds
  → BR-DRM-006 a house cannot hold more learners than its intake
  → backend/apps/dormitory/services/allocation_service.py::beds_taken, allocate
  → test_parity_capacity_is_enforced_not_merely_captured
  → test_the_house_intake_is_enforced

mks `Customlib::getHostaltype()` + `hostel.type varchar(50)`
  → FR-DRM-006 a hostel takes girls, boys or anyone
  → BR-DRM-003 a girls' hostel takes girls; a boys' hostel takes boys
  → backend/apps/dormitory/models.py::HostelType
  → backend/apps/dormitory/services/allocation_service.py::_check_gender
  → test_parity_the_hostel_type_is_checked

mks `hostel_rooms.cost_per_bed float(10,2)`  (written by 4, read by 0)
  → FR-DRM-007 what the beds are worth
  → backend/apps/dormitory/models.py::Room.boarding_fee
  → backend/apps/dormitory/services/allocation_service.py::occupancy
  → GET /api/v1/dormitory/occupancy/?export=csv
  → test_parity_the_boarding_fee_is_not_a_float
  → test_parity_the_boarding_fee_is_read

(no legacy source — one column could not hold a history)
  → FR-DRM-008 every bed a learner has had
  → backend/apps/dormitory/services/allocation_service.py::learner_history
  → GET /api/v1/dormitory/history/?learner=
  → test_a_learner_keeps_a_bed_history
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-DRM-007** ★ | `studenthosteldetails()` and `printHostelReport()` are the only two methods in `admin/Hostelroom.php` with **no permission check**, and they list every boarder with their guardian's phone number. The class-teacher narrowing beside them is **commented out** while `$carray` is still built from every class | **Deprecate** — `dormitory.report`, with `?mine=true` narrowing actually applied |
| **Authorisation** ★ | The module is duplicated four ways and **17 of 35 methods have no permission check**. `user/Hostel.php` extends bare `CI_Controller` — **no login at all** — and exposes `create`, `edit`, `delete` | **Deprecate** — one endpoint per resource, four permission codes, fails closed |
| **BR-DRM-002/004** ★ | Allocation is `students.hostel_room_id int(11) NOT NULL` — one integer on the learner, overwritten on every move. `NOT NULL` with no default means a day scholar carries `0`, a reference to a room that does not exist | **Deprecate** — `RoomAllocation` with `allocated_on` and `vacated_on` |
| **BR-DRM-001/006** ★ | `hostel_rooms.no_of_bed` and `hostel.intake` are validated as required on four controllers and read by **none** — nothing stopped a fifth learner in a four-bed room | **Deprecate** — both enforced, under a row lock |
| **BR-DRM-003** | `Customlib::getHostaltype()` is a hardcoded `Girls`/`Boys`/`Combine` array stored in a `varchar(50)`, **compared to nothing** | **Improve** — an allocation is checked against the house's type |
| **Money as a float** | `hostel_rooms.cost_per_bed float(10,2)` — written by four controllers, **read by none**. Boarding was never billed from it | **Deprecate** — `NUMERIC(18,4)`, and it reaches the occupancy report |
| **Insert-or-update** | `Hostel_model::addhostel()` is one function doing both on the presence of `id`, so a forged `id` in a create post silently overwrites another hostel | **Deprecate** — create and update are separate operations |
| **`is_active`** | `hostel.is_active varchar(255) DEFAULT 'no'` — never set by `create()` and never read by anything, so every hostel was born inactive and it made no difference | **Deprecate** — a real boolean, defaulting to active, and honoured |
| **Name keys** | `Hostelroom_model::searchHostelDetails()` matches on `hostel.hostel_name`, a name string | **Deprecate** — foreign keys |
| **BR-ACAD-009** | `studentHostelDetails()` carries the hardcoded `role_id == 2` class-teacher test | **Deprecate** — narrowing comes from the allocation data, via `own_class_sections` |
| **Misnamed method** | `Hostel_model::get_hostel($id)` queries **`hostel_rooms`** | **Deprecate** |
| **Types** | `updated_at varchar(50)` beside a real `created_at timestamp` | **Deprecate** |

### Not carried forward

| Legacy | Reason |
|---|---|
| `user/Hostel.php`, `user/Hostelroom.php` | The admin controller with the guards deleted; the first requires no login |
| `parent/Hostel.php`, `parent/Hostelroom.php` | The same, for the parent portal |
| `students.hostel_room_id` | One integer holding a whole boarding history |
| `hostel_rooms.cost_per_bed` | Money as a float that nothing read |
| `hostel_rooms.title` | A second name on a room beside `room_no`, referenced nowhere |

### Checked and *not* a defect

`Hostelroom_model::searchHostelDetails()` has a double comma in its select list
— `students.admission_no,,students.guardian_phone`. CodeIgniter 3's
`DB_query_builder::select()` explodes on `,` and skips empty values, so it is
swallowed rather than producing a syntax error. Noted here because it looks like
a fatal bug and is not.

---

## Module 18 — Transport

### ★ The transport roll *is* the hostel roll, copy-pasted — disabled guard and all

`admin/Route.php::studenttransportdetails()` opens with:

```php
$data['title'] = 'Student Hostel Details';
```

It is `admin/Hostelroom.php::studenthosteldetails()` with the model swapped, and
it carried the broken parts across intact. Both it and `printTransportReport()`
have **no `hasPrivilege` call** — the only two methods in `admin/Route.php`
without one — and both contain the same commented-out narrowing, verbatim down
to the stray spacing on the closing brace:

```php
//    if(($userdata["role_id"] == 2) && ($userdata["class_teacher"] == "yes")){
// $data["classlist"] =   $this->customlib->getClassbyteacher($userdata["id"]);
    if (!empty($data["classlist"])) {
        foreach ($data["classlist"] as $ckey => $cvalue) {
            $carray[] = $cvalue["id"];
        }
    }
//   }
```

This is the module-17 defect **propagated by copy-paste**, and this copy selects
*more* than the original:

```
students.father_name, students.mother_name,
students.father_phone, students.mother_phone, students.mobileno,
vehicles.driver_name, vehicles.driver_contact
```

Every child on a bus, both parents' names and phone numbers, the child's own
mobile, and the driver's contact — behind no permission check at all.

### ★ Money is a float in four places

`transport_route.fare float(10,2)`, and `student_transport_fees.amount`,
`.amount_discount` and `.amount_fine` — all `float(10,2)`, in a table whose
entire purpose is money, and in a **parallel fee table** the fee ledger knew
nothing about.

```
mks/application/controllers/admin/Route.php::studenttransportdetails
mks/application/controllers/admin/Route.php::printTransportReport
  → FR-TRN-001 who rides which route
  → BR-TRN-006 the roll is permissioned, and narrowed for a class teacher
  → IMP-P0-01 every module gets its own permission codes
  → backend/apps/transport/services/transport_service.py::transport_roll
  → backend/apps/transport/views.py::TransportRollView (transport.report)
  → GET /api/v1/transport/roll/?mine=true&export=csv
  → frontend/src/app/(app)/transport/roll/
  → test_parity_the_transport_roll_needs_a_permission
  → test_parity_the_class_teacher_narrowing_is_applied

mks/application/controllers/admin/Vehroute.php  (1 check / 4 methods)
mks/application/controllers/user/Route.php  (0 checks / 3 methods)
mks/application/controllers/parent/Route.php  (0 checks / 3 methods)
  → FR-TRN-002 one endpoint per resource, behind one permission
  → backend/apps/transport/views.py::RouteViewSet, VehicleAssignmentViewSet
  → frontend/src/app/(app)/transport/routes/
  → test_parity_a_learner_cannot_manage_routes
  → test_parity_vehicle_assignment_is_gated

mks `students.vehroute_id int(11)`  (0 when blank)
  → FR-TRN-003 a learner rides a route between two dates
  → BR-TRN-001 a learner rides at most one route at a time
  → BR-TRN-002 ending a ride records a date; it does not delete the allocation
  → backend/apps/transport/models.py::TransportAllocation
  → backend/apps/transport/services/transport_service.py::allocate, end_ride
  → POST /api/v1/transport/allocations/ · POST .../{id}/end/
  → frontend/src/app/(app)/transport/allocations/
  → test_parity_allocation_is_a_record_not_a_column
  → test_parity_a_walker_has_no_dangling_route

mks `students.vehroute_id` → `vehicle_routes`  (pinned to a bus)
  → FR-TRN-004 a learner rides a route; a bus serves the route separately
  → BR-TRN-004 moving a bus does not move the riders
  → backend/apps/transport/models.py::TransportAllocation.route
  → test_parity_a_learner_rides_a_route_not_a_bus
  → test_moving_a_bus_does_not_move_the_riders

mks `transport_route.fare float(10,2)`
  → FR-TRN-005 the fare a rider agreed
  → BR-TRN-003 the fare is copied when the learner joins
  → backend/apps/transport/models.py::TransportAllocation.fare
  → test_parity_the_fare_is_not_a_float
  → test_parity_the_fare_survives_a_repricing

mks `student_transport_fees` (a parallel fee table, 3 float money columns)
  → FR-TRN-006 a term's fare is billed on the learner's fee invoice
  → BR-TRN-005 charged once per term, onto an invoice that already exists
  → backend/apps/billing/services/invoicing_service.py::add_charge
  → backend/apps/finance/services/billing_posting_service.py::post_invoice_charge
  → backend/apps/transport/services/transport_service.py::charge_term, charge_route
  → POST /api/v1/transport/allocations/{id}/charge/   (an `approve` action)
  → test_parity_there_is_one_fee_ledger
  → test_parity_the_fare_reaches_the_ledger

mks `vehicle_routes` (route_id, vehicle_id, created_at — no end date)
  → FR-TRN-007 a bus serves a route between two dates
  → backend/apps/transport/models.py::VehicleAssignment
  → backend/apps/transport/services/transport_service.py::assign_vehicle, release_vehicle
  → test_parity_a_vehicle_assignment_has_an_end_date
  → test_releasing_a_bus_keeps_that_it_served

mks `transport_route.no_of_vehicle int`  (written by 4, reconciled by 0)
  → FR-TRN-008 how many buses serve a route
  → backend/apps/transport/services/transport_service.py::current_vehicles
  → GET /api/v1/transport/summary/?export=csv
  → test_parity_the_bus_count_is_not_stored

mks `vehicles` (a second vehicle register)
  → FR-TRN-009 a bus is a fleet vehicle
  → backend/apps/transport/models.py::VehicleAssignment.vehicle → fleet.Vehicle
  → test_parity_there_is_one_vehicle_register

(no legacy source — nothing reconciled fares against who was on a bus)
  → FR-TRN-010 current riders with no charge raised for a term
  → backend/apps/transport/services/transport_service.py::uncharged_riders
  → GET /api/v1/transport/uncharged/?term=&export=csv
  → test_uncharged_riders

(no legacy source — one column could not hold a history)
  → FR-TRN-011 every route a learner has ridden
  → backend/apps/transport/services/transport_service.py::learner_history
  → GET /api/v1/transport/history/?learner=
  → test_a_learner_keeps_a_route_history
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-TRN-006** ★ | `studenttransportdetails()` and `printTransportReport()` are the only two methods in `admin/Route.php` with **no permission check**. The first is the hostel method copy-pasted — still titled `'Student Hostel Details'` — with the class-teacher narrowing **commented out**, and it selects both parents' names and phone numbers, the learner's mobile and the driver's contact | **Deprecate** — `transport.report`, with `?mine=true` narrowing actually applied |
| **Authorisation** ★ | `admin/Vehroute.php` has **1 check across 4 methods** (`edit`, `delete` have none); `user/Route.php` and `parent/Route.php` have **0 across 3 each**, including `delete($id)` | **Deprecate** — one endpoint per resource, four permission codes, fails closed |
| **Money as a float** ★ | `transport_route.fare float(10,2)`; `student_transport_fees.amount`, `.amount_discount`, `.amount_fine` all `float(10,2)` | **Deprecate** — `NUMERIC(18,4)` |
| **Parallel fee table** ★ | Transport was billed through `student_transport_fees`, which the fee ledger knew nothing about, so a learner had two balances and neither was complete | **Deprecate** — a fare is a line on the learner's fee invoice |
| **BR-TRN-003** | Legacy read `transport_route.fare` whenever it rendered the roll, so raising a fare silently restated what every existing rider owed | **Improve** — the fare is copied at allocation |
| **BR-TRN-001/002** | Allocation is `students.vehroute_id int(11)`, set to `0` when blank: one integer, no dates, no history, and a dangling `0` for every non-rider | **Deprecate** — `TransportAllocation` with `started_on` and `ended_on` |
| **BR-TRN-004** | `vehroute_id` points at `vehicle_routes`, so moving a bus onto another route silently moved every learner assigned to it | **Deprecate** — a learner rides a *route* |
| **No end date** | `vehicle_routes` has `route_id`, `vehicle_id` and `created_at` only, so taking a bus off a route meant deleting the row — erasing that it ever served it | **Deprecate** — `effective_from` / `effective_to` |
| **Denormalised count** | `transport_route.no_of_vehicle int` written on create and edit, never reconciled against `vehicle_routes`, read only in the two unguarded controllers | **Deprecate** — counted from the assignments |
| **Second vehicle register** | `vehicles` — driver as `varchar(50)`, year as `varchar(4)`, **no `is_active` at all**, defaults of the literal string `'None'` | **Deprecate** — reuses `fleet.Vehicle` from module 12 |
| **Latent SQL injection** | `Route_model::getClass()` and `::getSection()` interpolate `$student_id` / `$class_id` straight into `db->query()`. **No callers anywhere**, so latent rather than reachable — but one caller away | **Deprecate** — every query goes through the ORM |
| **Name keys** | `searchTransportDetails()` matches on `transport_route.route_title` and `vehicles.vehicle_no` | **Deprecate** — foreign keys |
| **Unbounded search** | `searchTransportDetails()` applies the session filter only inside its three conditional branches, so a search with no criteria returns **every session ever recorded** | **Deprecate** — filters are explicit and additive |
| **Dropped filter** | `studentTransportDetails()` lost the `students.is_active = 'yes'` filter its own commented-out predecessor still carries, so withdrawn learners appear on the roll | **Deprecate** — the roll is derived from current allocations |
| **BR-ACAD-009** | `studentTransportDetails()` carries the hardcoded `role_id == 2` class-teacher test | **Deprecate** — narrowing comes from the allocation data |
| **Types** | `transport_route.is_active varchar(255) DEFAULT 'no'` — and **every route in production is `'no'`**; `student_transport_fees.date varchar(50)`; `updated_at varchar(50)` beside a real `created_at timestamp` | **Deprecate** |

### Not carried forward

| Legacy | Reason |
|---|---|
| `user/Route.php`, `parent/Route.php` | Unguarded copies exposing create/edit/delete |
| `students.vehroute_id` | One integer holding a whole transport history, pointing at a bus |
| `transport_route.no_of_vehicle` | A counter nothing maintained |
| `vehicles` | A second vehicle register; `fleet.Vehicle` replaces it |
| `student_transport_fees` | A parallel fee ledger with three float money columns |
| `Route_model::getClass()` / `::getSection()` | Dead code containing an injection sink |

---

## Module 19 — Medical

### ★ The delete button on every medical screen deletes a department

All three controllers do the same thing:

```php
// Medical.php, Medical_details.php, Allergies.php
function delete($id) {
    if (!$this->rbac->hasPrivilege('class', 'can_delete')) { access_denied(); }
    $data['title'] = 'Cashbook_details';          // copy-paste residue
    $this->departments_model->remove($id);
    redirect('medical');
}
```

`Departments_model::remove()` is `DELETE FROM fd_department WHERE id = $id`. So
pressing delete on a practitioner, a medical detail **or** an allergy deletes a
**department** by that id, and the medical row survives. Each medical model has
a correct `remove($id)` of its own — dead code, called by nothing.

### ★ Health records are gated on the Academics `class` permission

All **six** `hasPrivilege` calls across the three controllers name `class`, and
only role 1 (Admin) holds `class` among the live roles (Blueprint §4.3). Two
consequences are worse than the borrowed code itself:

* Creating a health record happens inside `index()`, gated on `can_view` — so
  **permission to look at the class list is enough to write one**.
* `edit($id)` has **no permission check at all**, in all three controllers.
  That is 6 checks across 12 methods.

### ★ What a teacher needs to know is not the whole record

A class teacher must know a child carries an adrenaline pen. They do not need
the consultation history, the diagnosis or the practitioner's notes. Legacy had
one undifferentiated `medical_details` row behind one borrowed permission, so
the only options were everything or nothing.

```
mks/application/controllers/Medical.php::delete
mks/application/controllers/Medical_details.php::delete
mks/application/controllers/Allergies.php::delete
  → FR-MED-001 deleting a medical row deletes that row
  → BR-MED-004 and nothing else
  → backend/apps/medical/views.py::MedicalPractitionerViewSet.destroy
  → DELETE /api/v1/medical/practitioners/{id}/ · /allergies/{id}/
  → test_parity_deleting_a_practitioner_does_not_delete_a_department
  → test_parity_withdrawing_an_allergy_does_not_delete_a_department

mks: 6 × hasPrivilege('class', …) across 3 controllers
  → FR-MED-002 medical has its own permission codes
  → IMP-P0-01 every module gets its own codes
  → backend/apps/core/management/commands/seed_foundation.py (medical.*)
  → test_parity_medical_has_its_own_permission_codes

mks/application/controllers/Medical_details.php::index  (write inside can_view)
  → FR-MED-003 writing a health record needs `add`, not `view`
  → backend/apps/medical/views.py::MedicalRecordViewSet.create
  → POST /api/v1/medical/records/
  → test_parity_writing_a_record_is_not_a_view_permission

mks: `edit($id)` with no check, in all three controllers
  → FR-MED-004 editing is gated
  → test_parity_editing_is_gated

(no legacy source — one record, one borrowed permission)
  → FR-MED-005 staff are told what to do without being given the file
  → BR-MED-002 a class teacher sees safety-critical alerts, never records
  → backend/apps/medical/models.py::MedicalAlert
  → backend/apps/medical/services/medical_service.py::staff_alerts
  → GET /api/v1/medical/staff-alerts/?mine=true&export=csv
  → frontend/src/app/(app)/medical/alerts/
  → test_parity_a_teacher_is_told_what_to_do_not_given_the_file
  → test_a_teacher_sees_the_action_not_the_history

(no legacy source — no audit trail of any kind)
  → FR-MED-006 every read of a clinical record is logged
  → BR-MED-003
  → backend/apps/medical/models.py::MedicalAccessLog
  → backend/apps/medical/services/medical_service.py::log_access, access_report
  → GET /api/v1/medical/access-log/?export=csv
  → frontend/src/app/(app)/medical/access-log/
  → test_parity_reads_are_recorded
  → test_parity_the_access_log_is_append_only

mks `medical_details.student_id/doctor/allergy varchar(200)`
  → FR-MED-007 the learner, practitioner and allergy are keys
  → BR-MED-006
  → backend/apps/medical/models.py::MedicalRecord, MedicalAlert
  → test_parity_the_learner_is_a_key_not_a_string
  → test_the_practitioner_is_a_key

mks `medical_details.status varchar(200)` / `period varchar(200)`
  → FR-MED-008 severity is a defined scale
  → backend/apps/medical/models.py::AlertSeverity
  → test_parity_severity_is_a_choice_not_free_text

mks `active int(11)` (all three tables), no created_at/updated_at anywhere
  → FR-MED-009 real booleans and real timestamps
  → test_parity_active_is_a_boolean
  → test_parity_there_are_timestamps

(no legacy source — nowhere to put a follow-up date)
  → FR-MED-010 consultations whose follow-up has arrived
  → backend/apps/medical/services/medical_service.py::follow_ups_due
  → GET /api/v1/medical/follow-ups/?export=csv
  → test_follow_ups_due
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-MED-004** ★ | `delete()` in **all three** controllers calls `departments_model->remove($id)` — `DELETE FROM fd_department` — so deleting a practitioner, medical detail or allergy destroys a **department** and leaves the medical row. Each model's own correct `remove()` is dead code | **Deprecate** — deleting a row deletes that row |
| **Authorisation** ★ | All **six** `hasPrivilege` calls name the Academics `class` code; only Admin holds it | **Deprecate** — five medical codes (IMP-P0-01) |
| **Write via view** ★ | Creating a health record happens inside `index()`, gated on `can_view` | **Deprecate** — writing needs `medical.record` `add` |
| **Unguarded edit** ★ | `edit($id)` has **no check at all**, in all three controllers — 6 checks across 12 methods | **Deprecate** |
| **BR-MED-002** ★ | One undifferentiated record behind one permission: a teacher saw everything or nothing | **Improve** — `medical.alert` (what to do) is separate from `medical.record` (the file) |
| **BR-MED-003** ★ | **No audit trail of any kind** — not who wrote a row, not who read one, not when it was created | **Improve** — `MedicalAccessLog`, append-only |
| **BR-MED-006** | `medical_details.student_id`, `.doctor` and `.allergy` are `varchar(200)` free text, though `medical` and `allergies` both exist as tables to point at | **Deprecate** — foreign keys |
| **Date as text** | `date_captured` is `varchar(200)` in `medical` and `varchar(20)` in `medical_details` — the same field, two widths — written as `date('d-m-Y h:i:sa')`, a **21-character** string. In the `varchar(20)` column that is one character too long | **Deprecate** — real timestamps |
| **Undefined fields** | `period varchar(200)` and `status varchar(200)` are free text with no defined meaning, so nothing could sort, filter or escalate | **Deprecate** — `duration` is descriptive; `severity` is a defined scale |
| **BR-MED-005** | No dates on an alert, so a note about a broken arm stayed on the record for ever | **Improve** — `starts_on` / `ends_on`, and withdrawal |
| **Types** | `active int(11)` for a boolean in all three tables; `allergies.allergies` — a column named after its own table | **Deprecate** |
| **Insert-or-update** | `add()` does both on the presence of `id`, and `Medical_model::update($id)` is a **getter** that runs a SELECT | **Deprecate** |
| **Copy-paste residue** | `$data['title'] = 'Cashbook_details';` sits in the delete methods of `Medical_details.php` and `Allergies.php` | **Deprecate** |
| **Never used** | All three tables are **empty in the production data**: the module was built and never used | Noted — there is no legacy data to migrate, and no baseline to compare against |

### Not carried forward

| Legacy | Reason |
|---|---|
| `medical_details.student_id` / `.doctor` / `.allergy` | The learner, doctor and allergy as free text |
| `medical_details.period` / `.status` | Free text with no defined meaning |
| `date_captured` | A hand-formatted string that overflows its own column |
| `Medical_model::update()` as a getter | A method whose name says the opposite of what it does |

### A note on scope

Because the legacy tables are empty, this module has **no migration source and
no parity baseline**. Every decision here is an Improve or a Deprecate against
the *code*, not against observed behaviour — recorded so that nobody later reads
a green parity suite as evidence the two systems agree on data. They have no data
to agree on.

---

## Module 20 — Sport

### ★ Not one `sport` or `teams` permission code is ever checked

Across `Sport.php`, `Teams.php` and `Teammember.php` there are 17
`hasPrivilege` calls, and **every one names another module's code**:

| Code | Owner | Calls |
|---|---|---|
| `collect_fees` | Billing | 9 |
| `class` | Academics | 5 |
| `fees_statement` | Billing | 1 |
| `search_due_fees` | Billing | 1 |
| `search_fees_payment` | Billing | 1 |

The Blueprint recorded that `Teammember` "uses `collect_fees`". The sharper fact
is that **the sport module has no permission of its own anywhere** — the codes
`sport` and `teams` are never checked, by anything.

### ★ `Teammember.php` is `Studentfee.php` copy-pasted

635 lines against 750, and **24 of its 27 method names are shared** with the
billing controller — `addstudentfee`, `deleteFee`, `deleteStudentDiscount`,
`deleteTransportFee`, `feesearch`, `geBalanceFee`, `getStuFeetypeBalance`,
`check_deposit`, `printFeesByGroupArray`… Only `sport_search()` and
`search_student_sport()` are its own.

The copy did **not** degrade the permission checks — it reproduced them
faithfully, holes included. In *both* controllers these have no check at all:

* `addstudentfee()` — **the method that takes the money**
* `delete($id)`, `deleteStudentDiscount()`, `deleteTransportFee()`
* `reportbyclass()`, `printFeesByName()`, `printFeesByGroup()`,
  `printFeesByGroupArray()`, `addfeegroup()`

That is 15 of `Teammember`'s 27 methods unguarded. Because the defect was
duplicated rather than introduced, fixing one controller would have left the
other open.

```
mks/application/controllers/Sport.php   (3 checks / 5 methods, all `class`)
mks/application/controllers/Teams.php   (2 checks / 4 methods, all `class`)
mks/application/controllers/Teammember.php (12 checks / 27 methods, all Billing)
  → FR-SPT-001 sport has permission codes of its own
  → IMP-P0-01 every module gets its own codes
  → backend/apps/core/management/commands/seed_foundation.py (sport.*)
  → test_parity_sport_has_permission_codes_of_its_own
  → test_parity_a_teacher_cannot_manage_squads

mks/application/controllers/Teammember.php::addstudentfee  (no check)
  → FR-SPT-002 taking money is gated, and is an `approve`
  → backend/apps/sport/views.py::TeamMembershipViewSet.charge
  → POST /api/v1/sport/memberships/{id}/charge/
  → test_parity_taking_money_is_gated

mks/application/controllers/Teammember.php  (Studentfee.php copy-pasted)
  → FR-SPT-003 a team fee is a fee, on the learner's own invoice
  → BR-SPT-005 charged once per term, onto an invoice that exists
  → backend/apps/billing/services/invoicing_service.py::add_charge
  → backend/apps/sport/services/sport_service.py::charge_term, charge_team
  → frontend/src/app/(app)/sport/teams/
  → test_parity_there_is_no_second_fee_system

mks `teams.sportcode varchar(200)` / `student_sport.sportcode varchar(100)`
  → FR-SPT-004 a team belongs to a sport by key
  → BR-SPT-001
  → backend/apps/sport/models.py::Team.sport
  → test_parity_the_sport_is_a_key_not_a_sportcode_string

mks `student_sport` (student_id varchar(100), active int(11), no dates)
  → FR-SPT-005 a learner plays for a team between two dates
  → BR-SPT-002 one squad per sport at a time
  → BR-SPT-003 leaving records a date; it does not delete the membership
  → backend/apps/sport/models.py::TeamMembership
  → backend/apps/sport/services/sport_service.py::join_team, leave_team
  → POST /api/v1/sport/memberships/ · POST .../{id}/leave/
  → test_parity_membership_is_dated_not_flagged
  → test_parity_the_learner_is_a_key_not_a_string

(no legacy source — no fee on a team at all)
  → FR-SPT-006 the fee is copied when the learner joins
  → BR-SPT-004
  → backend/apps/sport/models.py::TeamMembership.fee
  → test_parity_the_fee_survives_a_repricing

(no legacy source — no notion of a squad size)
  → FR-SPT-007 a squad cannot exceed its limit
  → BR-SPT-006
  → backend/apps/sport/services/sport_service.py::join_team
  → test_a_squad_limit_is_enforced

mks `sport.gender` / `sport_categories.gender` (varchar(200), checked by nothing)
  → FR-SPT-008 a girls' team takes girls
  → backend/apps/sport/services/sport_service.py::_check_eligibility
  → test_a_girls_team_takes_girls

mks `sport.team varchar(200)` beside the `teams` table
mks `sport.across` / `sport.down` (varchar(200), referenced nowhere)
mks `sport_categories` (repeats age_group and gender; `sport` a name string)
  → FR-SPT-009 the model states each thing once
  → test_parity_the_team_relationship_is_stated_once
  → test_parity_age_group_and_gender_belong_to_the_team
  → test_parity_the_dead_columns_are_gone

mks `teams.coachname varchar(200)`
  → FR-SPT-010 the coach is a member of staff
  → backend/apps/sport/models.py::Team.coach → staff.StaffProfile
  → test_parity_the_coach_is_a_person

(no legacy source — sport and fees were the same copied controller)
  → FR-SPT-011 current players with no charge raised for a term
  → backend/apps/sport/services/sport_service.py::uncharged_players
  → GET /api/v1/sport/uncharged/?term=&export=csv
  → test_uncharged_players

(no legacy source — no team, no dates, no history)
  → FR-SPT-012 every squad a learner has played for
  → backend/apps/sport/services/sport_service.py::learner_history
  → GET /api/v1/sport/history/?learner=
  → test_a_learner_keeps_a_playing_history
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Authorisation** ★ | **All 17 checks borrow another module's code** — 9 `collect_fees`, 5 `class`, 3 other Billing codes. `sport` and `teams` are never checked by anything | **Deprecate** — four sport codes (IMP-P0-01) |
| **Unguarded money** ★ | `Teammember::addstudentfee()` — the method that records a fee payment — has **no permission check**, nor do `delete()`, `deleteStudentDiscount()`, `deleteTransportFee()` and five report methods. 15 of 27 methods | **Deprecate** — charging is an `approve` action |
| **Duplicated controller** ★ | `Teammember.php` is `Studentfee.php` copy-pasted: **24 of 27 method names shared**, and the permission holes reproduced faithfully. Fixing one would have left the other open | **Deprecate** — one fee system; a team fee is a line on the learner's invoice |
| **BR-SPT-001** ★ | Everything joins on `sportcode varchar(200)`: `teams.sportcode` and `student_sport.sportcode` both point at `sport.sportcode`, so renaming a code detaches every team and every membership | **Deprecate** — foreign keys |
| **BR-SPT-002/003** | `student_sport` is `sportcode varchar(100)`, `student_id varchar(100)` and `active int(11)` — no team, no dates, no history. A learner who left and one who never joined looked identical | **Deprecate** — `TeamMembership` with `joined_on` and `left_on` |
| **Relationship stated twice** | `sport.team varchar(200)` names a team on the *sport* row, alongside the `teams` table already keyed by `sportcode` | **Deprecate** — stated once |
| **Duplicated attributes** | `sport` carries `gender` and `age_group`; `sport_categories` repeats both, with its `sport` column a name string. One row exists: `(1, 'soccer', 'under 16', 'Male', 1)` | **Deprecate** — they belong to the team |
| **Unchecked eligibility** | `gender varchar(200)` on two tables, compared to nothing | **Improve** — a girls' team takes girls |
| **Dead columns** | `sport.across` and `sport.down`, both `varchar(200)`, referenced nowhere in any controller or model | **Deprecate** |
| **Name keys** | `teams.coachname varchar(200)` | **Deprecate** — `staff.StaffProfile` |
| **No fee, no limit** | A team had neither a fee nor a squad size; what a learner owed was whatever was typed into the copied billing screen | **Improve** — `fee` copied at joining, `max_players` enforced |
| **Types** | `active int(11)` in all four tables; `date_captured` is `varchar(50)`, `varchar(50)` and `varchar(100)` across three tables — the same field, three widths | **Deprecate** |
| **Never used** | `sport`, `teams` and `student_sport` are **empty in the production data**; only `sport_categories` has a single row | Noted — no migration source, no parity baseline |

### Not carried forward

| Legacy | Reason |
|---|---|
| `Teammember.php` | `Studentfee.php` copy-pasted; Billing (module 7) already owns fee collection |
| `sportcode` as a join key | A string that detaches everything when renamed |
| `student_sport.active` | A flag standing in for dates |
| `sport.team` | The relationship stated a second time |
| `sport.across` / `sport.down` | Referenced nowhere |
| `sport_categories` | Repeats `age_group` and `gender`; superseded by `Team` |

### A note on scope

As with Medical, three of the four legacy tables are **empty in production**, so
this module has **no migration source and no parity baseline**. Every decision
is an Improve or a Deprecate against the *code*, not against observed behaviour.

---

## Module 21 — Discipline

### ★ The module that never landed

`admin/Discipline.php` is the **best-guarded controller in the codebase**. It has
12 `hasPrivilege` calls across 14 methods, and — unlike Uniforms, Dormitory,
Transport, Medical or Sport, every one of which borrows another module's code —
**every check names its own**:

| Code | Calls |
|---|---|
| `incident` | 7 |
| `incident_category` | 3 |
| `incident_type` | 2 |

The code is right. Three things make it unusable anyway:

1. **The three permission codes do not exist in `permission_category`.** So
   `hasPermission('incident-can_view')` can never match, and all 12 correct
   checks deny everyone.

2. **The only way in is a role-*name* string comparison.** `Rbac::hasPrivilege()`
   opens with:

   ```php
   if ($logged_user_role == 'Super Admin') {
       return true;
   }
   ```

   With the codes missing, that short-circuit is the sole route in — so renaming
   the Super Admin role would make Discipline reachable by nobody at all.

3. **The three tables do not exist.** `incident_reports`, `incident_types` and
   `incident_categories` are absent from the database, so even Super Admin's
   queries would fail on the first join.

```
mks/application/controllers/admin/Discipline.php  (12 checks, 3 missing codes)
  → FR-DIS-001 the permission codes exist, so the checks mean something
  → IMP-P0-01
  → backend/apps/core/management/commands/seed_foundation.py (discipline.*)
  → test_parity_the_permission_codes_exist

mks/application/libraries/Rbac.php::hasPrivilege  ($role == 'Super Admin')
  → FR-DIS-002 access follows the permission, not the role's name
  → backend/apps/core/permissions.py::HasModulePermission
  → test_parity_access_does_not_depend_on_a_role_name

mks `incident_reports` / `incident_types` / `incident_categories`  (absent)
  → FR-DIS-003 the tables exist
  → backend/apps/discipline/models.py
  → test_parity_the_tables_exist

mks `incident_reports.action_taken`  (one column, overwritten on each edit)
  → FR-DIS-004 actions accumulate
  → BR-DIS-004
  → backend/apps/discipline/models.py::IncidentAction
  → backend/apps/discipline/services/discipline_service.py::add_action
  → POST /api/v1/discipline/incidents/{id}/actions/
  → test_parity_actions_are_not_overwritten

mks/application/controllers/admin/Discipline.php::delete_incident_report
  → FR-DIS-005 a report made in error is withdrawn, and says why
  → BR-DIS-006
  → backend/apps/discipline/services/discipline_service.py::withdraw_incident
  → POST /api/v1/discipline/incidents/{id}/withdraw/   (an `approve` action)
  → test_parity_an_incident_is_withdrawn_not_deleted
  → test_parity_an_incident_cannot_be_hard_deleted_through_the_api

(no legacy source — there was no severity column)
  → FR-DIS-006 an incident has a severity, so it can be triaged
  → BR-DIS-001 / BR-DIS-002 a serious incident cannot close without an outcome
  → backend/apps/discipline/models.py::Severity
  → backend/apps/discipline/services/discipline_service.py::resolve_incident
  → GET /api/v1/discipline/follow-ups/?export=csv
  → test_parity_severity_exists_and_is_a_choice
  → test_a_serious_incident_must_record_an_outcome

mks `reported_to` / `reported_by`  (trim|required free-text form fields)
  → FR-DIS-007 the reporter is a member of staff
  → backend/apps/discipline/models.py::Incident.reported_by → staff.StaffProfile
  → test_parity_the_reporter_is_a_person

mks `incident_reports.class_id` + `.section_id`  (two loose columns)
  → FR-DIS-008 a class-section is one key
  → test_parity_the_class_is_one_key_not_two

mks/application/controllers/admin/Discipline.php::incident_reports_list
  → FR-DIS-009 the log is permissioned, and narrowed for a class teacher
  → BR-DIS-005
  → backend/apps/discipline/services/discipline_service.py::incident_log
  → GET /api/v1/discipline/log/?mine=true&export=csv
  → frontend/src/app/(app)/discipline/log/
  → test_a_teacher_sees_only_their_own_classes

(no legacy source — nowhere to record it)
  → FR-DIS-010 whether the guardian has been told
  → POST /api/v1/discipline/incidents/{id}/guardian-informed/
  → test_recording_that_the_guardian_was_told
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Missing codes** ★ | `incident`, `incident_category` and `incident_type` are checked 12 times and **exist nowhere in `permission_category`**, so every check denies everyone | **Deprecate** — the codes are seeded |
| **Role-name gate** ★ | `Rbac::hasPrivilege()` returns true for `$logged_user_role == 'Super Admin'` — a comparison on the role's **name**. With the codes missing this was the only way in; renaming the role would have closed the module to everyone | **Deprecate** — access follows the permission |
| **Missing tables** ★ | `incident_reports`, `incident_types` and `incident_categories` are **absent from the database** | **Deprecate** — the tables exist |
| **BR-DIS-004** | `action_taken` is a single column that each edit overwrites, so an incident shows only its most recent handling | **Improve** — `IncidentAction` accumulates |
| **BR-DIS-006** | `delete_incident_report($id)` removes the row — a behaviour record about a child, gone without trace | **Improve** — withdrawn with a stated reason; soft-deleted underneath |
| **No severity** ★ | There is **no severity column at all**, so a late arrival and a serious assault are the same kind of row and nothing can be triaged or escalated | **Improve** — a four-point scale, and serious incidents cannot close without an outcome |
| **Name keys** | `reported_to` and `reported_by` are `trim|required` free-text form fields | **Deprecate** — `staff.StaffProfile` |
| **Split key** | `class_id` and `section_id` as two loose columns | **Improve** — one `ClassSection` |
| **Code mismatch** | `edit_incident_type($id)` checks `incident can_edit`, not `incident_type can_edit` — which is what `incident_types()` and `delete_incident_type()` use for the same resource | **Deprecate** — one code per resource |
| **Unguarded method** | `get_students_by_class_section()` has no check. With `__construct` it is one of only two — a far better ratio than any other module here | **Deprecate** |
| **Duplicate models** | Two models for the same three absent tables: `admin/Discipline_model.php` (182 lines, loaded by the controller) and `Incidentreport_model.php` (95 lines, used only by `admin/Bireports.php`) | **Deprecate** — one service, which BI will read |
| **No guardian record** | Nowhere to note that the guardian had been told | **Improve** — `guardian_informed_on` |

### Not carried forward

| Legacy | Reason |
|---|---|
| `incident_reports.action_taken` as the only record | Overwritten on each edit |
| `delete_incident_report()` | Destroys a behaviour record |
| `reported_to` / `reported_by` as text | Free-text where a person belongs |
| `class_id` + `section_id` | One relationship split across two columns |
| `Incidentreport_model.php` | A second model for the same tables |

### A note on scope

The tables never existed, so this module has **no legacy data, no migration
source and no parity baseline**. Every decision is an Improve or a Deprecate
against the *code* — which, uniquely in this codebase, was largely correct. What
was missing was everything around it.

---

## Module 22 — Certificates

### ★ Producing the documents is unguarded. Only looking at the list is checked.

| Controller | Checks | Methods |
|---|---|---|
| `admin/Certificate.php` | 6 | 7 |
| `admin/Studentidcard.php` | 3 | 6 |
| `admin/Generatecertificate.php` | **1** | 6 |
| `admin/Generateidcard.php` | **1** | 5 |

The two *generation* controllers — the ones that actually produce documents —
have a check on `index()` and nothing else:

```php
public function generate($student, $class, $certificate) {
    $certificateResult = $this->Generatecertificate_model->getcertificatebyid($certificate);
    $resultlist = $this->student_model->searchByClassStudent($class, $student);
    $this->load->view('admin/certificate/transfercertificate', $data);
}
```

The learner id comes **straight off the URL**, with no permission check and no
ownership test. Any authenticated admin-area user can produce a transfer
certificate for any learner by walking ids. `generatemultiple()` and
`generatemultipledd()` do the same in bulk from a POSTed JSON array.
`Studentidcard::delete($id)` has no check either, though
`Certificate::delete($id)` does.

### ★ `design_certificate` is missing from the database because its checks were commented out

```php
// if(!$this->rbac->hasPrivilege('design_certificate','can_view')){
//      access_denied();
//      }
```

Both occurrences — `Certificate::index()` and `::view1()`. This is the same
"code not in the DB" symptom as Discipline (module 21) with the **opposite**
consequence: there, live checks named absent codes and denied everyone; here the
checks were disabled, so those paths run with no gate at all. The other four
codes — `student_certificate`, `student_id_card`, `generate_certificate`,
`generate_id_card` — do exist.

### ★ Nothing records that a certificate was ever issued

`certificates` and `id_card` hold **templates**. There is no table anywhere in
the dump that records a document having been produced for a learner: not when,
not by whom, not from which template. A school cannot answer "did we ever issue
this child a transfer certificate?"

```
mks/application/controllers/admin/Generatecertificate.php::generate
mks/application/controllers/admin/Generateidcard.php::generate
  → FR-CRT-001 producing a document needs a permission
  → FR-CRT-002 the recipient comes from a request body, not the URL
  → backend/apps/certificates/views.py::IssuedDocumentViewSet.certificate, .id_card
  → POST /api/v1/certificates/issued/certificate/
  → test_parity_producing_a_document_is_gated
  → test_parity_the_learner_is_not_taken_off_the_url

mks/application/controllers/admin/Certificate.php  (design_certificate commented out)
  → FR-CRT-003 designing needs a permission
  → IMP-P0-01
  → backend/apps/core/management/commands/seed_foundation.py (certificates.template)
  → test_parity_designing_is_gated

(no legacy source — no table recorded an issue)
  → FR-CRT-004 every issue is recorded, with a serial
  → BR-CRT-002
  → backend/apps/certificates/models.py::IssuedDocument
  → backend/apps/certificates/services/issuing_service.py::issue_certificate
  → GET /api/v1/certificates/register/?export=csv
  → frontend/src/app/(app)/certificates/register/
  → test_parity_an_issue_is_recorded

(no legacy source — re-rendered from the current template every time)
  → FR-CRT-005 the wording is frozen at issue
  → BR-CRT-003
  → backend/apps/certificates/models.py::IssuedDocument.rendered_body
  → test_parity_the_wording_is_frozen_at_issue

mks `certificates.certificate_text`  ([name], [dob], [present_address] …)
  → FR-CRT-006 placeholders are validated against a registry
  → BR-CRT-001
  → backend/apps/certificates/services/issuing_service.py::unknown_tokens
  → test_parity_an_unknown_placeholder_is_caught
  → test_parity_every_token_resolves

mks `id_card` (nine `enable_* tinyint(1)` columns)
  → FR-CRT-007 which fields to print is a set
  → BR-CRT-006
  → backend/apps/certificates/models.py::IdCardTemplate.visible_fields
  → test_parity_the_id_card_fields_are_a_set_not_columns

mks `id_card.school_name` / `.school_address`
  → FR-CRT-008 the school comes from the school profile
  → test_parity_the_school_is_not_copied_onto_the_template

(no legacy source — no expiry anywhere)
  → FR-CRT-009 an ID card expires
  → BR-CRT-005
  → GET /api/v1/certificates/expiring/?export=csv
  → test_parity_an_id_card_has_an_expiry

mks/application/controllers/admin/Studentidcard.php::delete  (no check)
  → FR-CRT-010 a document is revoked, never deleted
  → BR-CRT-004
  → POST /api/v1/certificates/issued/{id}/revoke/   (an `approve` action)
  → test_parity_a_document_is_revoked_not_deleted

mks `certificates.created_for tinyint(1) COMMENT '1 = staff, 2 = students'`
  → FR-CRT-011 the audience is a defined choice
  → test_parity_the_audience_is_a_choice_not_a_tinyint
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Unguarded generation** ★ | `Generatecertificate` has **1 check across 6 methods**, `Generateidcard` 1 across 5. `search()`, `generate()`, `generatemultiple()` and `generatemultipledd()` all run ungated | **Deprecate** — issuing needs `certificates.issue` |
| **Learner id off the URL** ★ | `generate($student, $class, $certificate)` renders from ids in the path, with no check and no ownership test | **Deprecate** — a POST with a body, and an unknown learner is refused |
| **Commented-out check** ★ | `design_certificate` is absent from the DB because **both its checks are commented out**, so those paths run with no gate | **Deprecate** — `certificates.template` |
| **No issue record** ★ | `certificates` and `id_card` hold templates; **nothing records that a document was produced** — not when, not by whom, not from which template | **Improve** — `IssuedDocument`, with a serial |
| **BR-CRT-003** | Re-rendered from the current template each time, so editing the wording restates what was already handed over | **Improve** — `rendered_body` frozen at issue |
| **BR-CRT-001** | `[name]`, `[dob]`, `[present_address]` tokens with no validation — an unknown token printed **literally** onto the document | **Improve** — a per-audience registry, refused on save |
| **BR-CRT-006** | `id_card` carries **nine `enable_* tinyint(1)` columns**, so printing one more thing needs a schema migration | **Deprecate** — a validated set |
| **Duplicated school** | `id_card.school_name varchar(100)` and `.school_address varchar(500)` copy the school profile onto every template, so renaming the school leaves old cards wrong | **Deprecate** — read from the profile |
| **No expiry** ★ | Nothing anywhere expires, so a card printed in Grade 1 is as valid as one printed yesterday | **Improve** — `valid_until`, and an expiring-cards report |
| **Unguarded delete** | `Studentidcard::delete($id)` has no permission check, though `Certificate::delete($id)` does | **Deprecate** |
| **Enum in a comment** | `created_for tinyint(1) COMMENT '1 = staff, 2 = students'` — MySQL's boolean type holding a two-valued enum, documented only in a SQL comment | **Deprecate** — a defined choice |
| **Dates as text** | `certificates.created_at varchar(100)` **and** `updated_at varchar(100)`; `id_card` has no timestamps at all | **Deprecate** |
| **Unitless layout** | `header_height`, `content_height`, `footer_height`, `content_width`, `enable_image_height` as bare `int(11)` | **Improve** — named `_mm` |
| **Vendor sample only** | Both tables contain only the demo row — "Mount Carmel School", "110 Kings Street, CA", `samplelogo12.png` | Noted — nothing real to migrate |

### Not carried forward

| Legacy | Reason |
|---|---|
| `Generatecertificate::generate()` as a GET | Renders a document from ids on the URL with no check |
| `id_card.enable_*` columns | Nine booleans where a set belongs |
| `id_card.school_name` / `.school_address` | The school profile, copied |
| `certificates.created_for` | A boolean column holding an enum |
| `certificates.created_at` / `.updated_at` as varchar | Dates as text |

### A note on scope

Both tables hold only the vendor's sample row, so there is **no real legacy data
and no parity baseline**. Every decision is an Improve or a Deprecate against
the code.

---

## Module 23 — Help Desk / Front Office

### ★ The file downloads have no permission check, and build a path from the URL

Front Office is otherwise the **best-guarded area of the legacy codebase**: 40
`hasPrivilege` calls across 59 methods, eight of its own permission codes, and
**every one of those codes exists in the database**. The gap is specific, and it
is the file handling:

```php
public function download($documents) {
    $this->load->helper('download');
    $filepath = "./uploads/front_office/dispatch_receive/" . $documents;
    $data = file_get_contents($filepath);
    force_download($documents, $data);
}
```

The same method appears in `Dispatch.php`, `Visitors.php` and `Complaint.php` —
none of them checked. `Dispatch::imagedelete($id, $image)` is unguarded too, and
it deletes an attachment.

On the traversal risk, stated precisely: `permitted_uri_chars`
(`a-z 0-9~%.:_\-@\=`) blocks a literal `/` in a URI segment, which stops the
simplest traversal. Whether an encoded separator survives the web server and
CodeIgniter's decoding is server-dependent and **has not been tested here**. The
**missing authorisation is unambiguous either way**: any authenticated
admin-area user can fetch or delete any front-office attachment.

### ★ None of the five registers has a status, an owner, or a timestamp

`enquiry`, `visitors_book`, `general_calls`, `dispatch_receive` and `complaint`
record an intake and stop. `assigned` is a `varchar` name string in two of them.
`complaint` — the register that most needs a resolution state — **has no status
column at all**, only a single `action_taken varchar(200)` that each edit
overwrites. There is no notion of a ticket, an owner, a state or a due date
anywhere.

### ★ The visitor book cannot say who is in the building

`visitors_book.in_time varchar(20)` and `.out_time varchar(20)` — times as
**text**. Nothing can compute how long a visitor stayed, sort by arrival, or
answer the one question a visitor book exists for.

```
mks/application/controllers/admin/Dispatch.php::download, ::imagedelete
mks/application/controllers/admin/Visitors.php::download
mks/application/controllers/admin/Complaint.php::download
  → FR-HLP-001 an attachment is reached through a permissioned resource
  → backend/apps/helpdesk/models.py::PostalItem.attachment, Complaint.attachment
  → test_parity_attachments_are_not_fetched_by_filename
  → test_parity_deleting_an_attachment_is_gated

mks `complaint` (no status column)
  → FR-HLP-002 a complaint has a state and a resolution
  → BR-HLP-003
  → backend/apps/helpdesk/models.py::Complaint.status, TicketStatus
  → backend/apps/helpdesk/services/frontoffice_service.py::resolve_complaint
  → POST /api/v1/helpdesk/complaints/{id}/resolve/
  → frontend/src/app/(app)/helpdesk/complaints/
  → test_parity_a_complaint_has_a_status

mks `enquiry.status varchar(100)`
  → FR-HLP-003 the state is a defined choice
  → test_parity_the_status_is_a_choice_not_free_text

mks `enquiry.assigned varchar(100)` / `complaint.assigned varchar(50)`
  → FR-HLP-004 the owner is a member of staff
  → backend/apps/helpdesk/services/frontoffice_service.py::assign
  → test_parity_the_owner_is_a_person

mks `complaint.action_taken varchar(200)` (overwritten on each edit)
  → FR-HLP-005 notes accumulate
  → BR-HLP-002
  → backend/apps/helpdesk/models.py::ActivityNote
  → POST /api/v1/helpdesk/complaints/{id}/notes/
  → test_parity_notes_are_not_overwritten

mks `visitors_book.in_time` / `.out_time varchar(20)`
  → FR-HLP-006 a visitor is signed in and out at real times
  → BR-HLP-004
  → backend/apps/helpdesk/services/frontoffice_service.py::sign_in, sign_out, on_site
  → GET /api/v1/helpdesk/on-site/?export=csv
  → frontend/src/app/(app)/helpdesk/visitors/
  → test_parity_visitor_times_are_timestamps
  → test_parity_who_is_on_site_is_answerable

mks `general_calls.call_dureation varchar(50)`
  → FR-HLP-007 call time is a number, and can be totalled
  → GET /api/v1/helpdesk/call-summary/?export=csv
  → test_parity_the_call_duration_is_a_number

mks `dispatch_receive.date varchar(20)` / `updated_at varchar(255)`
  → FR-HLP-008 a postal date is a date
  → test_parity_the_postal_date_is_a_date

mks `complaint.complaint_type varchar(15)` / `.source varchar(15)`
  → FR-HLP-009 the type is a key, and its name is not fifteen characters
  → test_parity_a_complaint_type_name_is_not_fifteen_characters

mks `enquiry.reference varchar(20)` / `visitors_book.purpose varchar(20)`
  → FR-HLP-010 the lookups are keys
  → test_parity_the_lookups_are_keys

mks `enquiry.class int(11)`
  → FR-HLP-011 the class is a foreign key
  → test_parity_the_class_is_a_key_not_a_bare_int

mks `enquiry.follow_up_date date NOT NULL` (no default)
mks `general_calls.follow_up_date date NOT NULL`
  → FR-HLP-012 a follow-up date may be absent
  → test_parity_a_follow_up_date_may_be_absent

(no legacy source — two registers, no shared state)
  → FR-HLP-013 everything open, in one list
  → backend/apps/helpdesk/services/frontoffice_service.py::open_tickets
  → GET /api/v1/helpdesk/open-tickets/?overdue=true&export=csv
  → frontend/src/app/(app)/helpdesk/desk/
  → test_open_tickets_covers_both_registers

(no legacy source — `source` was free text, and no link to an admission)
  → FR-HLP-014 where enquiries come from, and how many convert
  → GET /api/v1/helpdesk/enquiry-summary/?export=csv
  → test_the_enquiry_summary_shows_conversion
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Unguarded downloads** ★ | `download($documents)` in three controllers — **no permission check**, and the filename concatenated into a path unsanitised. `imagedelete($id, $image)` unguarded too | **Deprecate** — attachments are `FileField`s on permissioned resources; no endpoint takes a filename |
| **No complaint status** ★ | `complaint` has **no status column at all**, so nothing could say whether a complaint had been dealt with | **Improve** — a defined status, a resolution and a resolved date |
| **BR-HLP-004** ★ | `visitors_book.in_time`/`.out_time varchar(20)` — the visitor book could not answer who was on site | **Deprecate** — real timestamps, and an on-site report |
| **BR-HLP-002** | `complaint.action_taken varchar(200)` overwritten on each edit — the same shape as Discipline's incident record | **Improve** — `ActivityNote` accumulates |
| **Free-text state** | `enquiry.status varchar(100)`, so "closed", "Closed" and "done" were three states | **Deprecate** — a defined choice |
| **Name keys** | `enquiry.assigned varchar(100)`, `complaint.assigned varchar(50)` | **Deprecate** — `staff.StaffProfile` |
| **String lookups** | `enquiry.reference varchar(20)` and `visitors_book.purpose varchar(20)` named their tables by string | **Deprecate** — foreign keys |
| **Truncating type** | `complaint.complaint_type varchar(15)` held a type name in fifteen characters, though `complaint_type` was a table | **Deprecate** |
| **Bare int** | `enquiry.class int(11)` with no foreign key | **Deprecate** |
| **Zero dates** | `enquiry.follow_up_date` and `general_calls.follow_up_date` are `date NOT NULL` with no default, so a record needing no follow-up stored `0000-00-00` | **Deprecate** — nullable |
| **Misspelled column** | `general_calls.call_dureation varchar(50)` — misspelled **and** a duration as text, so call time could not be totalled | **Deprecate** |
| **Misspelled column** | `visitors_book.no_of_pepple` | **Deprecate** |
| **Date as text** | `dispatch_receive.date varchar(20)` beside a real `created_at timestamp`; `updated_at varchar(255)` | **Deprecate** |
| **No timestamps** | `enquiry`, `visitors_book`, `general_calls` and `complaint` have **no `created_at` or `updated_at` at all** | **Deprecate** |
| **Short contact** | `contact varchar(12)` on visitors and calls — an international number does not fit | **Deprecate** |
| **Misspelled code** | The permission code is `setup_font_office` — "font", not "front" | Noted — **misspelled identically in the database, so the checks do work**. A wart, not a defect |

### Not carried forward

| Legacy | Reason |
|---|---|
| `download($documents)` | An unguarded endpoint that builds a path from the URL |
| `imagedelete($id, $image)` | Unguarded file deletion |
| `complaint.action_taken` as the only record | Overwritten on each edit |
| `visitors_book.in_time` / `.out_time` | Times as text |
| `general_calls.call_dureation` | Misspelled, and untotallable |

### Checked and *not* a defect

`setup_font_office` looked like the `design_certificate` case from module 22 — a
misspelled code that would never match. It is misspelled the same way in
`permission_category`, so its nine checks work correctly. Verified before
reporting.

## Module 24 — Download Center

### ★ The access decision worked only by collation accident

The whole module turns on one column, and that column is a string:

```sql
`is_public` varchar(10) NOT NULL DEFAULT 'No'
```

The form posts a capitalised value:

```html
<input type="checkbox" value="Yes" name="visibility">
```

The controller stores it verbatim. The model reads it back in lower case:

```php
// Content_model.php:63
WHERE contents.is_public='yes'
```

`Yes` is not `yes`. The comparison matches **only** because MySQL's default
`utf8_general_ci` collation is case-insensitive. Change the column's collation
to anything case-sensitive — a migration, a dump-and-restore with different
defaults, a move to a different engine — and every public download in the school
silently disappears from every list, with no error anywhere.

### ★ Neither download endpoint checks anything

`admin/Content.php` carries 4 permission checks across 13 methods, and the one
on `index()` is **commented out**:

```php
// if(!$this->rbac->hasPrivilege('upload_content','can_view')){
//     access_denied();
// }
```

`user/Content.php` carries **none across 7**. And the method that actually hands
over the file ignores its own parameter:

```php
public function download($file) {
    $filepath = "./uploads/school_content/material/" . $this->uri->segment(7);
    $data = file_get_contents($filepath);
    force_download($this->uri->segment(7), $data);
}
```

The declared `$file` is unused; the filename comes from URI segment 7 and is
concatenated straight into a path. Any authenticated user can fetch any file in
the directory, regardless of who it was shared with.

### ★ Nothing was recorded, and nothing expired

`download()` writes no trace, so the school cannot say who took a file or
whether anything in the centre was read at all. `contents.is_active varchar(255)`
is written on insert and read by **nothing** — no query in the codebase filters
on it — so a file, once shared, was shared forever.

```
mks `contents.is_public varchar(10)` = 'Yes' vs `WHERE is_public='yes'`
mks/application/models/Content_model.php:63
  → FR-DWN-001 visibility is a defined choice
  → BR-DWN-001
  → backend/apps/downloads/models.py::Visibility, Download.visibility
  → test_parity_visibility_is_a_choice_not_a_string_comparison
  → test_parity_a_forged_visibility_is_rejected_at_the_api
  → test_parity_visibility_is_three_way_not_a_boolean

mks/application/controllers/admin/Content.php::download
mks/application/controllers/user/Content.php::download
  → FR-DWN-002 a file is addressed by key, and the caller is checked
  → BR-DWN-002
  → backend/apps/downloads/services/download_service.py::visible_to, may_fetch
  → GET /api/v1/downloads/files/{id}/fetch/
  → frontend/src/app/(app)/downloads/
  → test_parity_a_file_is_fetched_by_key_not_by_uri_segment
  → test_parity_the_fetch_is_authorised
  → test_parity_one_rule_serves_both_controllers

mks/application/controllers/admin/Content.php::index (check commented out)
  → FR-DWN-003 the check is the permission class, and it fails closed
  → test_parity_the_index_check_is_not_commented_out
  → test_someone_with_no_grant_is_refused

mks two controllers, two sets of rules (admin/ 4 of 13, user/ 0 of 7)
  → FR-DWN-004 one decision point serves the list and the file
  → backend/apps/downloads/services/download_service.py::visible_to
  → backend/apps/downloads/views.py::DownloadViewSet.get_queryset
  → test_the_list_and_the_file_agree

mks `$_FILES["file"]["type"]` chain (client-declared MIME, octet-stream twice)
  → FR-DWN-005 the upload is judged on its extension and its size
  → BR-DWN-005
  → backend/apps/downloads/services/download_service.py::validate_upload
  → test_parity_the_upload_is_judged_on_the_extension
  → test_a_forged_content_type_does_not_help

(no legacy source — there was no size limit at all)
  → FR-DWN-006 an upload has a ceiling
  → backend/apps/downloads/services/download_service.py::MAX_UPLOAD_BYTES
  → test_parity_there_is_an_upload_size_limit

mks `contents.is_active varchar(255)` (written, never read)
  → FR-DWN-007 availability is derived, and honoured
  → BR-DWN-003
  → backend/apps/downloads/models.py::Download.is_available
  → test_parity_availability_is_derived_not_a_dead_string
  → test_a_future_download_is_not_offered
  → test_an_expired_download_is_not_offered

mks delete removes the row
  → FR-DWN-008 withdrawing keeps the record
  → POST /api/v1/downloads/files/{id}/withdraw/
  → frontend/src/app/(app)/downloads/manage/
  → test_parity_withdrawing_keeps_the_record

mks `download()` writes no trace
  → FR-DWN-009 every fetch is recorded
  → BR-DWN-004
  → backend/apps/downloads/models.py::DownloadAccess
  → backend/apps/downloads/services/download_service.py::record_fetch
  → test_parity_every_fetch_is_recorded
  → test_parity_a_refused_fetch_is_not_counted

(no legacy source — nothing was recorded, so nothing could be reported)
  → FR-DWN-010 what is read, and what nobody reads
  → GET /api/v1/downloads/usage/?export=csv
  → GET /api/v1/downloads/never-fetched/?export=csv
  → frontend/src/app/(app)/downloads/usage/
  → test_the_usage_report
  → test_never_fetched

mks `content_class_sections` (a share table with no visibility mode)
  → FR-DWN-011 a share is to everyone, to roles, or to class-sections
  → backend/apps/downloads/models.py::DownloadRole, DownloadClassSection
  → test_a_role_share_reaches_only_that_role
  → test_a_class_share_reaches_only_that_class
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **BR-DWN-001** ★ | `is_public varchar(10)` holding `'Yes'`, compared against `'yes'`. Works **only** because MySQL's default collation is case-insensitive — one collation change from hiding every public download | **Deprecate** — a constrained choice on the column |
| **Unguarded download** ★ | `download($file)` ignores its own parameter, takes the filename from `$this->uri->segment(7)`, concatenates it into a path, and checks **nothing**. Present in both controllers | **Deprecate** — addressed by primary key, authorised against the same rule that built the list |
| **No checks at all** ★ | `user/Content.php` — **0 permission checks across 7 methods** | **Deprecate** — `HasModulePermission`, fails closed |
| **Commented-out check** ★ | `admin/Content.php::index()` opens with its own `hasPrivilege` call commented out | **Deprecate** |
| **Two sets of rules** | `admin/` (4 checks of 13) and `user/` (0 of 7) each decided visibility their own way | **Improve** — `visible_to()` is the single decision point for both the list and the file |
| **BR-DWN-005** | Upload validated `$_FILES["file"]["type"]` — the **client-declared** MIME type — against a chain listing `application/octet-stream` twice, the value a browser sends when it cannot identify a file | **Deprecate** — extension allow-list, server-side |
| **No size limit** | None at all, in a module whose purpose is accepting files | **Improve** — 25 MB |
| **Dead column** | `contents.is_active varchar(255)` written on insert, read by **no query in the codebase** | **Deprecate** — a real boolean, plus a date range |
| **No audit** | `download()` records nothing, so no one could say who took a file | **Improve** — `DownloadAccess` |
| **Binary visibility** | One bit — public or not. Sharing with one class or with staff only could not be expressed | **Improve** — everyone / roles / class-sections |
| **Type as label** | `content_type` held "Assignment", "Study Material", "Syllabus", "Other" as a string carrying no access meaning | **Deprecate** — `DownloadCategory` |

### Not carried forward

| Legacy | Reason |
|---|---|
| `is_public varchar(10)` | An access decision resting on a case-insensitive collation |
| `download($file)` | Unguarded, and builds a path from the URL |
| `user/Content.php` | No permission checks anywhere in it |
| `contents.is_active varchar(255)` | Written and never read |
| `$_FILES["type"]` validation | The browser decides what the file is |

### Checked and *not* a defect

The raw SQL in `Content_model.php` interpolates `$class_section_id` directly.
Traced the callers: the value comes from the session's own enrolment, not from
request input, so it is **not reachable** as an injection sink. Recorded because
the same shape in a future edit would be, not reported as live.

### Deviations from the Blueprint

| # | Blueprint said | Built instead | Why |
|---|---|---|---|
| D-24.1 | Nothing about who reads the centre | Added `learner` and `guardian` roles, each holding **`downloads.content` read-only and nothing else** | A download centre with no readers is not a download centre. The grants are deliberately narrow and module-scoped; broadening them is a later, explicit decision |
| D-24.2 | — | `HasModulePermission` now falls back to the lower-cased HTTP method when a view has no DRF `action` | **Found while building.** Every report in the codebase is an `APIView`, which has no `action`, so `permission_action_map` was silently discarded on all of them. This module's usage report — who fetched what — was readable by anyone holding `view`. Two preview endpoints (`currency` ConvertView, `partners` LinePreviewView) had the opposite problem and were unintentionally strict. Fixed centrally; see `test_an_apiview_maps_its_permission_by_http_method` |
| D-24.3 | — | `visible_to(include_unavailable=True)` for managers, `?available=true` to narrow | A manager who withdrew a file could not then see it, so the management screen lost the file the moment it was withdrawn. Readers are unaffected: the flag does nothing for them |
| D-24.4 | — | `NavItem.action` | Download Center is the first module with both readers and managers. The sidebar gated on `view` only, so a learner would have been shown "Manage Downloads" and "Usage" and met a 403 |

## Module 25 — Messages

Legacy split this across two unrelated halves — a notice board
(`send_notification`) and a mail/SMS blaster (`messages` + `admin/Mailsms.php`)
— and made the same mistake in both: **the permission check sat on the screen,
never on the act.**

### ★ The three methods that actually send have no permission check

`admin/Mailsms.php` carries **1 check across 9 methods**, and it is on
`compose()` — the method that renders the form:

```php
public function compose() {
    if (!$this->rbac->hasPrivilege('email_sms', 'can_view')) {
        access_denied();
    }
    ...
}
```

`send_individual()`, `send_group()` and `send_class()` — the three that email
and text every learner, guardian and staff member in the school — have **none**.
`search()` is unguarded too, and it returns names, **email addresses and mobile
numbers** for students, guardians or staff on a keyword. SMS costs money per
message, and none of it can be recalled.

### ★ `Mailsms::edit()` and `::delete()` are the vehicle controller, copy-pasted

```php
public function edit($id) {
    $data['title'] = 'Add Vehicle';
    $editvehicle   = $this->vehicle_model->get($id);
    ...
    $this->vehicle_model->add($data);
    redirect('admin/mailsms/index');
}

public function delete($id) {
    $data['title'] = 'Fees Master List';
    $this->vehicle_model->remove($id);
    redirect('admin/mailsms/index');
}
```

`admin/mailsms/delete/{id}` **destroys a vehicle from the fleet**, and neither
method is guarded. The two titles record the copy-paste twice over: one says
"Add Vehicle", the other "Fees Master List". This is the module-19 shape
(`delete()` calling `departments_model->remove()`) in a third module.

### ★ A group send records nobody

```php
$data = array(
    'is_group'   => 1,
    ...
    'group_list' => json_encode(array()),     // hardcoded empty
);
```

`send_individual()` and `send_class()` do store `user_list`; `send_group()` —
the one that reaches the whole school — stores an empty array. A school could
blast every parent it had and afterwards have no record of who received it.

And nothing records whether anything **arrived**: the return of
`$this->mailer->send_mail()` and `$this->smsgateway->sendSMS()` is discarded,
and the method finishes with

```php
echo json_encode(array('status' => 0, 'msg' => "Message sent successfully"));
```

unconditionally — including when `$this->mail_config` is empty and no mail was
attempted at all.

### ★ Recipients are resolved with no deduplication, off the wrong table

```php
} else if ($users_value == "parent") {
    $parent_array = $this->student_model->get();        // the STUDENT table
    foreach ($parent_array as $parent_key => $parent_value) {
        $array = array('email' => $parent_value['guardian_email'], ...);
        $user_array[] = $array;
    }
}
```

Selecting "parent" walks `students` and takes `guardian_email` off each row —
there is no guardian table in the query at all. So a guardian with two children
is mailed twice, and selecting both "student" and "parent" walks the same table
twice. Somebody holding two selected roles is emailed once per role.

### ★ The visibility columns are `varchar(10)` compared case-inconsistently

```sql
`visible_student` varchar(10) NOT NULL DEFAULT 'no',
`visible_staff`   varchar(10) NOT NULL DEFAULT 'no',
`visible_parent`  varchar(10) NOT NULL DEFAULT 'no',
```

The controller writes `'Yes'`/`'No'`. `getNotificationForStudent()` compares
`visible_student='Yes'`; `getUnreadStaffNotification()` compares
`visible_staff='yes'` — **in the same model file**, against columns whose
default is `'no'`. All of it works only because MySQL's default
`utf8_general_ci` is case-insensitive. This is module 24's collation accident
again, and here the codebase disagrees with itself about the spelling.

### ★ `updateStatusforStaff()` looks up the wrong column

```php
public function updateStatusforStaff($notification_id, $staff_id) {
    $this->db->where('notification_id', $notification_id);
    $this->db->where('parent_id', $staff_id);          // parent_id
    $q = $this->db->get('read_notification');
    if ($q->num_rows() > 0) { return true; }
    else {
        $data = array('notification_id' => ..., 'staff_id' => $staff_id);   // staff_id
        $this->db->insert('read_notification', $data);
    }
}
```

It queries `parent_id` and inserts `staff_id`, so the "already read?" test never
matches a staff read and **every click inserts another row**. It is
`updateStatusforParent()` copy-pasted with only the insert changed. And if a
staff id happens to collide with a parent id, it returns early and records
nothing.

### ★ The publish date is collected, validated, stored and never read

All four reader queries open with

```php
$date = date('Y-m-d');
```

and **not one of them uses `$date`**. `publish_date` is validated
`trim|required` in both `add()` and `edit()`. A notice written for next term
appears the moment it is saved. Beside it, `send_notification.is_active
varchar(255) DEFAULT 'no'` is written on insert and read by **no query in the
codebase** — the same dead column as module 24's `contents.is_active`.

### ★ The board is filtered in PHP, after selecting every row

```php
$notifications = $this->notification_model->get();      // SELECT * — no filter
foreach ($notifications as $key => $value) {
    if ($user_role->name == "Super Admin") { ...assign... }
    elseif ((in_array($role_id, $arr)) || ($value["created_id"] == $user_id)) { ...assign... }
    $data['notificationlist'][$key]["createdby_name"] = $created_by_name[...];
}
```

The last line runs for **every** row regardless of the branch above it, so a
notice the reader may not see still creates its entry in the list — the
visibility test decides what the row *contains*, not whether it exists. And
`$user_role->name == "Super Admin"` compares the role's **display name**, the
module-21 defect: renaming the role silently changes who can see the board.

### ★ Credentials in plain text, behind one check in eight methods

`emailconfig.smtp_password` and `smsconfig.password` hold the SMTP password and
every gateway API token in plain text, and `Emailconfig::index()` renders the
stored password back into an HTML input. `Smsconfig.php` carries **1 check
across 8 methods** — on `index()` — while `twilio()`, `clickatell()`,
`custom()`, `msgnineone()`, `smscountry()` and `textlocal()`, the six that
*write* the gateway configuration, have **none**.

```
mks/application/controllers/admin/Mailsms.php::send_individual, ::send_group, ::send_class
  → FR-MSG-001 sending is permissioned, and needs a stronger grant than composing
  → BR-MSG-001
  → backend/apps/messaging/views.py::CampaignViewSet.send (permission_action_map: approve)
  → POST /api/v1/messages/campaigns/{id}/send/
  → frontend/src/app/(app)/messages/compose/
  → test_parity_sending_is_permissioned
  → test_parity_the_gate_is_on_the_act_not_the_form
  → test_sending_needs_the_approve_grant

mks/application/controllers/admin/Mailsms.php::edit, ::delete (vehicle_model)
  → FR-MSG-002 no messaging endpoint touches another module's records
  → test_parity_there_is_no_endpoint_that_deletes_a_vehicle

mks `'group_list' => json_encode(array())`
  → FR-MSG-003 every recipient of a campaign is recorded, with what happened
  → BR-MSG-002
  → backend/apps/messaging/models.py::CampaignRecipient
  → GET /api/v1/messages/campaigns/{id}/recipients/
  → GET /api/v1/messages/campaigns/{id}/report/?export=csv
  → test_parity_every_recipient_is_recorded
  → test_the_delivery_report

mks `echo ... "Message sent successfully"` with return values discarded
  → FR-MSG-004 a campaign reports what happened, not success
  → BR-MSG-007
  → backend/apps/messaging/services/campaign_service.py::deliver
  → test_parity_a_campaign_reports_what_happened_not_success
  → test_a_failure_is_recorded_against_the_recipient
  → test_email_switched_off_fails_every_recipient

mks `send_group()` walking `students` for parents, with no deduplication
  → FR-MSG-005 a person is resolved once; an address is sent to once
  → BR-MSG-003
  → backend/apps/messaging/services/audience_service.py::resolve
  → backend/apps/messaging/models.py::CampaignRecipient (2 partial unique constraints)
  → test_parity_a_guardian_is_resolved_once
  → test_two_people_sharing_an_address_are_written_once
  → test_a_guardian_with_two_children_is_one_person

mks recipients resolved only while sending
  → FR-MSG-006 the cost is knowable before it is paid
  → GET /api/v1/messages/campaigns/{id}/preview/
  → frontend/src/app/(app)/messages/compose/
  → test_parity_the_cost_is_knowable_before_it_is_paid
  → test_the_preview_counts_before_sending

mks synchronous send loop inside the HTTP request
  → FR-MSG-007 sending happens on a worker
  → BR-MSG-007
  → backend/apps/messaging/tasks.py::run_campaign
  → test_parity_sending_happens_on_a_worker

mks `visible_student/_staff/_parent varchar(10)`, `='Yes'` vs `='yes'`
mks/application/models/Notification_model.php
  → FR-MSG-008 audience is a set of typed segments against real foreign keys
  → BR-MSG-004
  → backend/apps/messaging/models.py::AudienceKind, AnnouncementAudience, CampaignAudience
  → test_parity_visibility_is_typed_not_a_varchar_flag
  → test_parity_visibility_expresses_one_class

mks `$user_role->name == "Super Admin"`
  → FR-MSG-009 a role is a key, not a display name
  → test_parity_the_role_is_a_key_not_a_display_name

mks `Notification_model::get()` SELECT * + PHP filter, assignment outside the branch
  → FR-MSG-010 the filter happens in SQL, in one place
  → backend/apps/messaging/services/announcement_service.py::visible_to
  → test_parity_the_filter_happens_in_sql

mks `updateStatusforStaff()` — WHERE parent_id, INSERT staff_id
  → FR-MSG-011 a read is one person, one notice, once
  → BR-MSG-006
  → backend/apps/messaging/models.py::AnnouncementRead (uniq_announcement_read)
  → POST /api/v1/messages/announcements/{id}/read/
  → test_parity_a_read_is_recorded_once
  → test_parity_a_read_names_one_person_not_three_columns

mks `$date = date('Y-m-d');` assigned and never used, ×4
  → FR-MSG-012 a notice is visible only inside its publish window
  → BR-MSG-005
  → backend/apps/messaging/models.py::Announcement.is_current
  → test_parity_the_publish_date_is_honoured
  → test_a_future_notice_is_not_shown

mks `send_notification.is_active varchar(255)` (written, never read)
  → FR-MSG-013 a notice can be taken down without being destroyed
  → POST /api/v1/messages/announcements/{id}/withdraw/
  → test_parity_a_notice_can_come_down

mks `emailconfig.smtp_password`, `smsconfig.password` in plain text
mks/application/controllers/Smsconfig.php (1 check / 8 methods)
  → FR-MSG-014 credentials live in the environment, never in the database
  → BR-MSG-008
  → backend/apps/messaging/models.py::ChannelSettings
  → backend/apps/messaging/services/gateways.py::_credentials
  → GET/PATCH /api/v1/messages/channels/
  → frontend/src/app/(app)/settings/channels/
  → test_parity_no_credential_is_stored
  → test_parity_the_gateway_writers_are_permissioned
  → test_no_credential_is_ever_returned

mks `notification_setting` (5 rows, `is_mail` = '1' on all of them)
  → FR-MSG-015 a rule exists only for an event with a real trigger, and starts off
  → backend/apps/messaging/models.py::NotificationEvent, NotificationRule
  → backend/apps/messaging/services/notification_service.py
  → GET/PATCH /api/v1/messages/rules/
  → test_a_rule_starts_off
  → test_every_event_has_a_rule

(no legacy source — legacy notified nobody of an absence, and BR-ATT-006 left the hook)
  → FR-MSG-016 an absence notifies that learner's contacts, one message per learner
  → backend/apps/attendance/services/attendance_service.py::mark_learner_register
  → backend/apps/messaging/services/notification_service.py::learners_absent
  → test_taking_a_register_raises_the_absence
  → test_each_absent_learner_gets_their_own_notification

(no legacy source — `messages` had no `created_by`, no status, no sent time)
  → FR-MSG-017 an in-app message has an owner and a read state
  → GET /api/v1/messages/inbox/, GET /api/v1/messages/unread/
  → frontend/src/app/(app)/messages/inbox/
  → test_the_inbox_holds_your_own_messages
  → test_you_cannot_read_somebody_elses_message
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Unguarded sends** ★ | `admin/Mailsms.php` — **1 check across 9 methods**, on `compose()`, the method that renders the form. `send_individual()`, `send_group()` and `send_class()` have **none** | **Deprecate** — sending needs `approve` on `messaging.campaign`, a stronger grant than composing |
| **Vehicle copy-paste** ★ | `Mailsms::delete($id)` calls `vehicle_model->remove($id)` — **`admin/mailsms/delete/{id}` destroys a vehicle**, unguarded. `edit()` writes one. Titles say "Add Vehicle" and "Fees Master List" | **Deprecate** — the messaging app does not reference the fleet at all |
| **Unguarded contact search** ★ | `Mailsms::search()` returns names, emails and mobile numbers for students, guardians or staff on a keyword, with no check | **Deprecate** — audience resolution is server-side and returns counts, not contact lists |
| **No recipient record** ★ | `send_group()` stores `'group_list' => json_encode(array())` | **Deprecate** — one `CampaignRecipient` row per person per channel |
| **Always reports success** ★ | Return values of `send_mail()`/`sendSMS()` discarded; `"Message sent successfully"` echoed unconditionally | **Deprecate** — per-recipient status, and a campaign that fails says so |
| **No deduplication** ★ | `send_group()` walks `students` for guardians via `guardian_email`; appends per group with no dedup | **Deprecate** — resolved once per person, once per address, enforced by two partial unique constraints |
| **BR-MSG-001** ★ | Sending happened synchronously inside the request, thousands of network calls in one page load | **Improve** — a Celery task |
| **Collation accident** ★ | `visible_student/_staff/_parent varchar(10)` default `'no'`, written `'Yes'`, compared `='Yes'` in two queries and `='yes'` in a third, in the same file | **Deprecate** — typed audience segments against real foreign keys |
| **Duplicate reads** ★ | `updateStatusforStaff()` queries `parent_id`, inserts `staff_id` — the check never matches, every click adds a row | **Deprecate** — `(announcement, user)` unique in the database |
| **Dead publish date** ★ | `$date = date('Y-m-d');` assigned in four reader queries and used by none. `publish_date` validated required and never read | **Deprecate** — the window is honoured |
| **Dead column** | `send_notification.is_active varchar(255)` written on insert, read by no query | **Deprecate** — a real boolean, and withdrawal |
| **PHP-side filtering** ★ | `get()` selects every row; the controller filters in a loop, and sets `createdby_name` **outside** the visibility branch | **Deprecate** — one `Q` in SQL |
| **Role by display name** | `$user_role->name == "Super Admin"` | **Deprecate** — a foreign key, as in module 21 |
| **Plaintext credentials** ★ | SMTP password and gateway tokens in the database; the password rendered back into the settings form | **Deprecate** — environment only, never serialised |
| **Unguarded gateway writers** ★ | `Smsconfig.php` — **1 check across 8 methods**; the six that write credentials have none | **Deprecate** — `messaging.settings` with `change` |
| **Rules on by default** | `notification_setting` shipped with `is_mail` = `'1'` on all five rows | **Improve** — every rule starts off; a school opts in to spending money |
| **Rules with no trigger** | Five event types, most of whose gateways silently did nothing when unconfigured, so "off" and "never built" looked identical | **Improve** — only events with a real trigger exist |
| **Three id columns** | `read_notification` has `student_id`, `parent_id`, `staff_id`, all nullable, none a foreign key, nothing requiring exactly one | **Deprecate** — one `user` foreign key |
| **`updated_at varchar(50)`** | On `send_notification` and `read_notification`, `NOT NULL` with no default, so it stores `''` | **Deprecate** |
| **Booleans as strings and ints** | `messages.send_mail/send_sms/is_group/is_individual varchar(10)` beside `is_class int(10)` | **Deprecate** |
| **Lists in a text column** | `messages.group_list` and `.user_list` hold comma/JSON blobs instead of rows | **Deprecate** — `CampaignRecipient` |
| **No sender** | `messages` has **no `created_by`**, no status and no sent timestamp — nobody knows who blasted the school | **Deprecate** — `AuditedModel` plus status and timestamps |
| **Misspelled event** | `absent_attendence` — in the code *and* the seeded data | Noted — spelled consistently, so it worked; not carried forward |

### Not carried forward

| Legacy | Reason |
|---|---|
| `Mailsms::send_individual/send_group/send_class` | Unguarded, undeduplicated, unrecorded |
| `Mailsms::edit/delete` | They operate on vehicles |
| `Mailsms::search` | An unguarded contact-details endpoint |
| `visible_student/_staff/_parent` | An access decision resting on a case-insensitive collation |
| `updateStatusforStaff` | Queries one column and writes another |
| `read_notification`'s three id columns | No key, no constraint, no meaning |
| `emailconfig.smtp_password`, `smsconfig.password` | Credentials do not belong in the database |
| Push notifications (`app_key`, `parent_app_key`) | **No device registry exists in the new system.** Shipping a push channel with nothing behind it would be the mock functionality this rebuild forbids. Recorded as out of scope, not silently dropped — see OQ-10 |

### Checked and *not* a defect

`Notification_model::get($id)` interpolates `$id` straight into a raw query:
`$sql .= "where send_notification.id =" . $id;` — and `edit($id)`/`delete($id)`
take that id from the URL. That **is** reachable from request input, unlike the
sinks in modules 18 and 24. CodeIgniter's `permitted_uri_chars`
(`a-z 0-9~%.:_\-@\=`) blocks spaces, quotes and commas in a URI segment, which
stops the ordinary injection payloads; whether an encoded separator survives is
server-dependent and **has not been tested here**. Recorded as a genuine sink
with a partial mitigation rather than claimed as an exploited defect — the
rebuild uses the ORM, so it does not arise.

### Deviations from the Blueprint

| # | Blueprint said | Built instead | Why |
|---|---|---|---|
| D-25.1 | "**Scope down** — `messages` holds 1 row; real work is `send_notification`/Mailsms" | Built **both halves in full**, plus channel settings and notification rules | The row count measures how much the module was *used*, not how much it does. `messages` is in fact **empty** (0 rows, not 1) and `send_notification` holds one vendor sample — but the mail/SMS half is where the unguarded sends, the vehicle deletion and the unrecorded blasts live. Scoping it down would have left the worst defects in the module unaddressed |
| D-25.2 | — | An event notification is a **one-recipient campaign** | Keeping one delivery pipeline means one recipient record, one audit trail and one answer to "what have we sent this guardian?", rather than a second half-built path beside the first |
| D-25.3 | — | `NotificationEvent` lists **only the two events with a real trigger** | A rule row for an event nothing raises is a switch wired to nothing, and a school cannot tell it apart from one that is switched off. Legacy had five, most of them effectively inert |
| D-25.4 | — | Wired `fee_payment_received` into `billing.payment_service` and `learner_absent` into `attendance_service` | BR-ATT-006 explicitly recorded that absentees were collected "so guardians can be notified" and left the notifying unbuilt. Both hooks swallow their own failures — a misconfigured gateway must never roll back money that was taken |
| D-25.5 | — | Credentials from the environment; `ChannelSettings` holds no secret | The standing "no hard-coded secrets" constraint, and the alternative was inventing an encryption scheme for a database column |
| D-25.6 | — | **Push notifications out of scope**, recorded as OQ-10 | Legacy pushed via `students.app_key`/`parent_app_key`. No mobile app and no device registry exist here, and a push channel with nothing behind it would be mock functionality |
| D-25.7 | — | `manages_board()` requires `delete`, not `change` | A teacher holds `change` so they can withdraw their **own** notice; that must not hand them every notice posted to every other class's guardians. Legacy's one correct clause — "…or you created it" — is kept |
| D-25.8 | — | `requests` added to `requirements/base.txt` | The SMS gateways are real HTTP integrations, not stubs |

## Module 26 — General / Fixed-Assets / Financial Reports

### ★ All seven "Fixed Assets Reports" menu entries are broken, in two ways

The sidebar links seven `Fixedassetsreports` methods:

```
admin/fixedassetsreports/book
admin/fixedassetsreports/tax
admin/fixedassetsreports/asset_impairments
admin/fixedassetsreports/asset_listings
admin/fixedassetsreports/asset_type_listing
admin/fixedassetsreports/depreciation_method_listing
admin/fixedassetsreports/physical_location_listing
```

The controller defines **four**. `asset_type_listing`,
`depreciation_method_listing` and `physical_location_listing` have no method and
no view file — three plain 404s reached from the menu.

The four that exist are the **balance sheet view, copy-pasted**. `book.php`,
`tax.php`, `asset_impairments.php` and `asset_listings.php` are each 1,058 lines
— the same length as `balanceshe.php` — and `diff` against it yields **six
lines**: a page heading, a box title and a form action, each with its `---`
partner. They reference `$feeList`, `$journalList`, `$supplierList`,
`$uniformList`, `$gl_expenseList` and `$assetList`: the balance sheet's
variables.

And the controller passes **none of them**:

```php
public function book() {
    $this->session->set_userdata('top_menu', 'Fixed assets Reports');
    $this->session->set_userdata('sub_menu', 'fixedassetsreports/book');
    $data['title'] = 'Search Financial';        // all four say this

    $this->load->view('layout/header', $data);
    $this->load->view('fixedassetsreports/depreciation/book', $data);
    $this->load->view('layout/footer', $data);
}
```

No model call, no query, no POST handling, no permission check. Submitting the
form re-renders the same page. Four reports that render a balance-sheet skeleton
over undefined variables, and three that 404.

### ★ Not one of the four financial statements has a permission check

| Controller | `hasPrivilege` | Methods |
|---|---:|---:|
| `Balancesheet.php` | **0** | 4 |
| `Fixedassetsreports.php` | **0** | 5 |
| `Report.php` | **0** | 11 |
| `Trialbalance.php` | 2 | 6 |
| `Incomestatement.php` | 2 | 6 |
| `Cashflowstatement.php` | 2 | 5 |
| `Accounttransaction.php` | 2 | 5 |

The two checks in `Trialbalance`, `Incomestatement` and `Cashflowstatement` are
**not on the statements**. All three carry the same pair of copy-pasted methods
— `studentacademicreport()` and `printBalanceFeesByGroup()` — gated by
`balance_fees_report`, a permission belonging to a different report entirely.
`searchtrialbalance()`, `printtrialbalance()`, `searchstatement()`,
`printIncomestatement()` and `searchcashflows()` are unguarded.

`Accounttransaction.php`'s two checks both borrow **Academics `class`** — a GL
account transaction report gated by a teaching permission (§4.3). Its
`printSupplierReceipt()` and `printSupplierInvoice()` take an id from POST and
print the document with no check at all.

### ★ The statements are computed inside view files, and never checked

| View | Lines | Raw DB queries in the template |
|---|---:|---:|
| `trialbal.php` | 1,400 | 12 |
| `balanceshe.php` | 1,058 | 2 |
| `incomestate.php` | 951 | 9 |
| `accounttrans.php` | 770 | 17 |
| `cashflow.php` | 539 | 0 |

**40 raw queries inside templates.** One is dead on arrival:

```php
$this->db->where('Module', 'ST');
$query = $this->db->get('supplier_invoice');
$supplierLists = $query->result_array();     // assigned, never read
```

`$supplierLists` is never used; the loop below iterates `$supplierList`, the
controller's variable. The query runs on every render and its result is thrown
away.

**Nothing checks that anything balances.** `trialbal.php` accumulates
`$total_debit` and `$total_credit` and prints them side by side at lines
993-994 — nothing compares them. It could not have balanced anyway: lines 690
and 804 do `$total_debit += $cash;` and `$total_debit += $inventory;`, pushing
derived figures onto the debit column, so the two sides were never summing the
same population. `balanceshe.php` computes `$total_assets` and
`$total_liabilities_and_equity` independently and prints both, comparing
neither.

### ★ Figures classified by matching text

```php
// balanceshe.php:267 — labour or materials, by substring
if (isset($supplier['description']) && stripos($supplier['description'], 'labor') !== false) {
    $total_Labor += $cogs_amount;
} else {
    $total_Materials += $cogs_amount;
}

// balanceshe.php:223 — a sales return, by the cashbook's NAME
$name = strtolower(trim($journal['cashbook']));
if ($name === 'sales returns journal') { $sales_returns_total += $journal['credit']; }
if ($name === 'learner returns')       { $fees_returns_total  += $journal['credit']; }

// Balancesheet.php:134 — other income, by substring, off the DEBIT side
if (stripos($journal['description'], 'other income') !== false) {
    $other_income_total += $journal['debit'];
}
```

American spelling only, so "labour" fell through to materials. Rename the
cashbook and sales returns silently stop being deducted from revenue. And other
income is taken from the **debit** side, which is the wrong side for income.

### ★ Arithmetic that is simply wrong

```php
$amount = max($debit, $credit);      // Balancesheet.php:111
```

For an expense line. A credit to an expense account is a refund or a reversal;
`max()` adds it as a **positive expense**, so reversing an expense increases
expenses.

```php
$accounts_receivable = $total_revenue;      // balanceshe.php:238
```

Receivable set equal to revenue: every invoice ever raised shows as outstanding
and no payment ever reduces it.

```php
$inventory = $total_Materials + $total_Labor;
```

Inventory is every supplier invoice line ever, regardless of what has been
consumed or sold — and the same figures are simultaneously counted as cost of
sales, so a purchase is expensed and held as an asset at once.

`$prepaid_expenses` and `$short_term_investments` are read in four places and
**assigned nowhere in the codebase** — two balance-sheet lines that can never
render. Every amount is printed as `USD <?= number_format(...) ?>`, a hardcoded
literal in a system carrying a full multi-currency module.

### ★ GL accounts looked up by hardcoded row id, from inside the view

```php
// incomestate.php
$this->db->select('*')->from('glledger_account')->where('id', '100');   // Fees Income
$this->db->select('*')->from('glledger_account')->where('id', '158');   // Sales
$this->db->select('*')->from('glledger_account')->where('id', '142');   // Sales Uniform
```

with `$row ? $row->gl_code : 'N/A'` fallbacks, so reseeding the chart of accounts
makes the income statement degrade quietly rather than fail.

### ★ The same calculation, in two places, by design

`Balancesheet::calculate_net_profit()` is a 130-line method in the controller,
and `balanceshe.php` computes the same figure again. The controller's own
comment admits it: `// Calculate Expenses (aligned with view's logic)`.
`printbalancesheet()` re-fetches all sixteen datasets and calls the calculation
a third time.

```
mks sidebar → admin/fixedassetsreports/{asset_type,depreciation_method,physical_location}_listing
  (no controller method, no view file)
  → FR-RPT-001 every catalogue entry resolves to a real endpoint
  → BR-RPT-003
  → backend/apps/reporting/services/catalogue_service.py::broken_entries
  → GET /api/v1/reports/
  → frontend/src/app/(app)/reports/
  → test_parity_no_catalogue_entry_points_at_a_missing_endpoint
  → test_every_catalogue_entry_resolves_to_a_real_endpoint

mks `fixedassetsreports/depreciation/{book,tax,asset_impairments}.php`,
    `listing/asset_listings.php` = `balanceshe.php` copy-pasted (6-line diff)
  → FR-RPT-002 an asset report returns assets
  → backend/apps/reporting/services/asset_listing_service.py
  → GET /api/v1/reports/asset-listings/?group_by=…&export=csv
  → frontend/src/app/(app)/reports/asset-listings/
  → test_parity_a_fixed_asset_report_is_not_the_balance_sheet
  → test_parity_the_three_missing_listings_now_exist

mks `Fixedassetsreports::book()` etc — no data passed, no POST handling
  → FR-RPT-003 a report endpoint produces its own data
  → test_parity_a_report_endpoint_is_fed_its_data

mks `Balancesheet.php` 0/4, `Fixedassetsreports.php` 0/5, `Report.php` 0/11
mks `Trialbalance/Incomestatement/Cashflowstatement` — 2 checks each, both on
    copy-pasted `balance_fees_report` methods, none on the statements
  → FR-RPT-004 every reporting endpoint is permissioned
  → BR-RPT-004
  → backend/apps/reporting/views.py (HasModulePermission on all four views)
  → test_parity_the_cash_flow_is_permissioned
  → test_parity_every_reporting_view_declares_a_module
  → test_a_teacher_cannot_read_the_cash_flow

mks `Accounttransaction.php` — both checks borrow Academics `class`
  → FR-RPT-005 a financial report is gated by a financial permission
  → `reporting.financial`
  → test_the_catalogue_offers_only_what_you_may_open

mks `trialbal.php:993-994` — debit and credit totals printed, never compared
  → FR-RPT-006 the trial balance states whether it balances
  → backend/apps/reporting/services/statement_service.py::_checks
  → GET /api/v1/reports/statements/
  → test_parity_the_trial_balance_is_checked

mks `balanceshe.php` — assets and liabilities+equity printed, never compared
  → FR-RPT-007 the balance sheet states whether it balances
  → test_parity_the_balance_sheet_is_checked

(no legacy source — legacy's cash flow could not be tied to anything)
  → FR-RPT-008 the cash flow reconciles to the cash accounts, or says it does not
  → BR-RPT-001, BR-RPT-002
  → backend/apps/reporting/services/cashflow_service.py::cash_flow_statement
  → GET /api/v1/reports/cash-flow/?export=csv
  → frontend/src/app/(app)/reports/cash-flow/
  → test_parity_the_cash_flow_ties_to_the_cash_accounts
  → test_depreciation_is_added_back
  → test_an_unclassified_equity_account_is_reported

mks `Balancesheet::calculate_net_profit()` + the same logic again in the view
  → FR-RPT-009 one figure, computed once, and the pack proves its readers agree
  → BR-RPT-005
  → test_parity_the_surplus_is_computed_once

mks `stripos($supplier['description'], 'labor')`, `=== 'sales returns journal'`
  → FR-RPT-010 classification is a column on the account
  → backend/apps/finance/models.py::Account.is_non_cash_charge, .cash_flow_section
  → test_parity_an_account_is_classified_by_a_column_not_a_substring

mks `where('id', '100')` / `'142'` / `'158'` with `'N/A'` fallbacks, in a view
  → FR-RPT-011 an account is addressed by its unique code, and a missing one errors
  → test_parity_a_gl_account_is_not_found_by_hardcoded_row_id

mks `$accounts_receivable = $total_revenue;`
  → FR-RPT-012 receivables carry their own balance
  → test_parity_receivables_are_not_set_equal_to_revenue

mks 40 raw `$this->db->` calls inside view templates
  → FR-RPT-013 no report queries from a template
  → test_parity_no_report_issues_its_own_queries_from_a_template

mks `USD <?= number_format($x, 2) ?>` hardcoded
  → FR-RPT-014 amounts are unformatted strings; currency is a school setting
  → test_parity_the_currency_is_not_hardcoded_to_usd

mks `$prepaid_expenses`, `$short_term_investments` — read, never assigned
  → FR-RPT-015 a response carries only fields something produced
  → test_parity_undefined_variables_cannot_reach_a_report

mks `$impairements = 0` hardcoded in Book_depreciation; impairment report empty
  → FR-RPT-016 an impairment is measured, recorded and posted
  → BR-FAS-015, BR-FAS-016, BR-FAS-017
  → backend/apps/fixedassets/models.py::AssetImpairment
  → backend/apps/fixedassets/services/impairment_service.py
  → GET/POST /api/v1/reports/asset-impairments/
  → frontend/src/app/(app)/reports/impairments/
  → test_parity_impairment_is_computed_rather_than_hardcoded_to_zero
  → test_parity_an_impairment_reaches_the_ledger
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Four reports are one file** ★ | `book.php`, `tax.php`, `asset_impairments.php`, `asset_listings.php` are `balanceshe.php` copy-pasted, differing in **six lines** | **Deprecate** — one listing endpoint with a grouping |
| **Three menu links 404** ★ | `asset_type_listing`, `depreciation_method_listing`, `physical_location_listing` have no method and no view | **Deprecate** — a catalogue that resolves every route, checked by a test |
| **Reports fed no data** ★ | All four `Fixedassetsreports` methods pass nothing and handle no POST | **Deprecate** |
| **No permission on any statement** ★ | `Balancesheet` 0/4, `Fixedassetsreports` 0/5, `Report.php` 0/11; the other three have 2 checks each, all on copy-pasted `balance_fees_report` methods | **Deprecate** — `reporting.financial` on every endpoint |
| **Permission borrowing** | `Accounttransaction.php` gates a GL report on Academics `class` | **Deprecate** |
| **Unguarded document printing** | `printSupplierReceipt()`/`printSupplierInvoice()` take an id from POST, no check | **Deprecate** |
| **Nothing balances** ★ | The trial balance prints two totals and never compares them; so does the balance sheet | **Deprecate** — explicit checks, reported |
| **A trial balance that cannot balance** ★ | `$total_debit += $cash;` and `+= $inventory;` push derived figures onto one column | **Deprecate** — every figure from posted journal lines |
| **`max($debit, $credit)`** ★ | An expense reversal is added as a positive expense | **Deprecate** — signed movement |
| **`$accounts_receivable = $total_revenue`** ★ | Payments never reduce receivables | **Deprecate** |
| **Classification by substring** ★ | `stripos($description,'labor')`; `=== 'sales returns journal'` on a cashbook name | **Deprecate** — a column on the account |
| **Hardcoded row ids** ★ | `where('id','100'/'142'/'158')` in a view, with `'N/A'` fallbacks | **Deprecate** — unique codes |
| **40 queries in templates** ★ | And one whose result is assigned to an unread variable | **Deprecate** |
| **The same calculation twice** | `calculate_net_profit()` in the controller and again in the view, "aligned" by hand | **Deprecate** |
| **Undefined variables** | `$prepaid_expenses`, `$short_term_investments` read, never assigned | **Deprecate** |
| **Hardcoded `USD`** | In a system with a multi-currency module | **Deprecate** |
| **Inventory never consumed** | Every supplier line held as inventory *and* expensed as cost of sales | **Deprecate** |
| **`$impairements = 0`** ★ | Hardcoded, never computed, with a report that showed a balance sheet | **Improve** — a real impairment, posted |
| **Debug string as an error** | `echo "PLEASE NOTHING HAS BEEN SUBMITTED TO FORM"` | **Deprecate** |
| **Screen and print disagree** | `index()` calls `customer_income_TO_FROMS`, `printIncomeReport()` calls `customer_income_TO_FROM` | **Deprecate** — one service |

### Not carried forward

| Legacy | Reason |
|---|---|
| `Fixedassetsreports.php` | Four methods that pass no data, three menu links to nothing |
| `book.php`, `tax.php`, `asset_impairments.php`, `asset_listings.php` | The balance sheet, copy-pasted four times |
| `calculate_net_profit()` | Duplicated in the view by design |
| The in-view `$this->db->` queries | A template is not a data layer |
| `$accounts_receivable = $total_revenue` | Not what a receivable is |
| `max($debit, $credit)` | Not what a debit and a credit are |

### Deferred, with a reason

| Item | Why |
|---|---|
| **Tax depreciation** (`fixedassetsreports/tax`) | A second depreciation basis for tax purposes is a **jurisdiction policy decision**, not a defect to fix: it needs a tax authority's rates and rules before it can mean anything. Legacy's version was the balance sheet copy-pasted, so there is no behaviour to preserve and nothing is lost by waiting for the decision. Recorded as **OQ-11** |

### Checked and *not* a defect

`Balancesheet::calculate_net_profit()` deduplicates fee invoices with
`$processed_invoices[$invoice['id']]` before summing. That looks like a
workaround for a join fan-out — and it is — but the deduplication itself is
correct, and removing it would double-count. The defect is the fan-out in
`getFeesummary()`, not the guard against it. Recorded rather than reported as a
calculation error.

### Deviations from the Blueprint

| # | Blueprint said | Built instead | Why |
|---|---|---|---|
| D-26.1 | Row 29 groups "Reports (General/FA/Financial/BI)" as one module with 8 tables | Built **General + Fixed-Assets + Financial**; BI stays module 27 | The roadmap already splits them at 26 and 27, and BI is a different shape of problem |
| D-26.2 | — | Most of the financial statements **already existed** | Module 9 built the trial balance, income statement, balance sheet, general ledger and cash book against the posted GL. Module 26 adds what was genuinely missing — the cash flow — rather than rebuilding what is there |
| D-26.3 | — | `Account.is_non_cash_charge` and `Account.cash_flow_section` added to module 9 | The cash flow needs to know which accounts are non-cash and which are investing or financing. Held as columns because legacy held the same question as a substring of a description |
| D-26.4 | — | A third state, `non_cash`, on `cash_flow_section` | Without it the contra account of a depreciation charge is counted twice — once as the add-back, again as a movement in working capital. Proved by `test_depreciation_is_added_back` |
| D-26.5 | — | `AssetImpairment` added to module 10 | Module 10 recorded `$impairements = 0` as a legacy defect and left it. The "Asset Impairments" report cannot be honest without it |
| D-26.6 | — | Module 10's `net_book_value()` and depreciation cap now subtract impairment | Otherwise an impaired asset shows at its un-impaired value and keeps depreciating against the original cost, ending below its residual |
| D-26.7 | — | `fixedassets.asset` gains an `approve` action | Writing an asset down recognises a loss and posts to the ledger. The accountant holds it (`fixedassets.*: FULL`); the school administrator does not (`RW`) — module 10's separation of duties, extended |
| D-26.8 | — | Accounts `1600`, `5700`, `5800` added to the seeded chart | Depreciation and impairment had no accounts to post to in the default chart; categories had to be wired by hand before anything could post |
| D-26.9 | — | The cash flow reports `unclassified` accounts when it does not reconcile | A statement that says "these three accounts need a section" is actionable; one that silently reports a wrong number is not |

## Module 27 — BI Reports

### ★ Nine BI report views are the balance sheet, copy-pasted

`ipo/academic.php`, `ipo/attendance.php`, `ipo/behavioral.php`,
`ipo/feesoutstanding.php`, `ipo/gross.php`, `ipo/outstanding.php`,
`ipo/profitability.php`, `ipo/stockcons.php` and
`financial/invoiced_received.php` are each **1,058 lines** — the length of
`balanceshe.php` — and `diff` against it yields **four lines**, which is **two
changed lines**:

```
28c28
<   <h3 class="box-title">... $this->lang->line('balance_sheet'); ?></h3>
---
>   <h3 class="box-title">... $this->lang->line('profitabilityanalysis'); ?></h3>
33c33
<   <form ... action="<?php echo site_url('admin/balancesheet/searchbalancesheet'); ?>"
---
>   <form ... action="<?php echo site_url('admin/BIreports/profitability'); ?>"
```

So "Profitability Analysis", "Academic Performance", "Behavioural", "Stock
Consumption" and "Gross Margin" all render a **balance sheet**. And unlike
module 26's fixed-asset reports — which were fed nothing and so rendered an
empty skeleton — `profitability()` fetches the balance sheet's twelve datasets
first, so the page renders a *plausible* balance sheet under the wrong title.

With module 26's four fixed-asset reports, **thirteen "reports" in this system
are the same file.**

### ★ Three BI reports call a method that does not exist

`financial()` (line 42, 53), `outstanding_uniform()` (384, 395) and
`fees_uniform()` (466, 477) each call:

```php
$data['net_profit'] = $this->calculate_net_profit(
    $data['feeList'], $data['customerIncomeList'], ...
);
```

`calculate_net_profit()` is defined in exactly one place in the codebase:

```
application/controllers/admin/Balancesheet.php:12:
    private function calculate_net_profit($feeData, ...)
```

`private`, on an unrelated controller. `Bireports extends Admin_Controller` and
cannot reach it. The call is a fatal **"Call to undefined method
Bireports::calculate_net_profit()"** — raised *after* sixteen model queries have
run, so the report does all of its work and then dies.

`financial()` is the BI module's front page.

### ★ 2 permission checks across 41 methods — and it is the same dead pair again

```
application/controllers/admin/BIreports.php
  2330:  function studentacademicreport() {
  2331:      if (!$this->rbac->hasPrivilege('balance_fees_report', 'can_view')) {
  2493:  function printBalanceFeesByGroup() {
  2494:      if (!$this->rbac->hasPrivilege('balance_fees_report', 'can_view')) {
```

The identical `studentacademicreport()` / `printBalanceFeesByGroup()` pair,
gated by `balance_fees_report`, is the **only** permission check in four
separate controllers: `Trialbalance.php`, `Incomestatement.php`,
`Cashflowstatement.php` and `BIreports.php`. In all four it guards a method that
has nothing to do with the controller's purpose, and in all four it is what
makes the file *look* guarded.

**39 of 41 BI methods are unguarded** — including every one that shows
collections, outstanding fees, exam results and discipline. The `reporting`
codes that would have gated them (`transaction_report`) exist in the database
and are never checked.

### ★ 25 dead view files, some diverged by over a thousand lines

`application/views/BIreports/new folder/` — a directory literally named "new
folder" — holds **21** view files. `BIreports/financial/dashboard/` holds 4
more. **Nothing loads either tree.** Some are byte-identical to the live copies
(`dashboard/acadash.php`, `ipo/gross.php`); others have diverged badly —
`financial/total_fees.php` by 1,142 lines and `uniform/sales.php` by 1,340. A
developer editing the wrong copy changes nothing, and there is no way to tell
which is which by looking.

### The rest

`BireportsZ.php` declares `class BIIreports` — three I's. CodeIgniter routes by
matching the class name to the filename, so this controller is **unreachable**;
its two methods fetch no data anyway. The sidebar links
`admin/bireports/dropoutvswellnessindex`, for which **no method exists** — a
404 from the menu. `$data['title'] = 'uniform'` appears on **18 of 41** methods,
including Profitability Analysis and Academic Performance; `'Search Financial'`
on 6 more. The BI views carry **38 raw `$this->db->` queries** inside templates
(`ipo/` 16, `dashboard/` 8, `financial/` 8, `uniform/` 6) across **37,399 lines**
of view code. And the whole suite is spelled `learnerperfomance`.

```
mks/application/views/BIreports/ipo/*.php, financial/invoiced_received.php
  = balanceshe.php with two lines changed
  → FR-BI-001 a report returns its own shape, not another report's
  → backend/apps/analytics/views.py (three endpoints, three shapes)
  → test_parity_no_bi_report_is_a_copy_of_another
  → test_parity_the_analytics_app_does_not_reach_into_the_balance_sheet

mks Bireports::financial(), ::outstanding_uniform(), ::fees_uniform()
  → $this->calculate_net_profit() — private, on Balancesheet, undefined here
  → FR-BI-002 every endpoint runs
  → test_parity_no_endpoint_calls_a_method_that_does_not_exist

mks BIreports.php — 2 checks / 41 methods, both `balance_fees_report`
  (the same copy-pasted pair as Trialbalance, Incomestatement, Cashflowstatement)
  → FR-BI-003 every BI endpoint is permissioned
  → backend/apps/analytics/views.py (`reporting.bi` on all four)
  → test_parity_every_bi_endpoint_is_permissioned

mks `transaction_report` defined in the DB, never checked
  → FR-BI-004 a BI grant reveals nothing on its own
  → BR-BI-002
  → backend/apps/analytics/services/kpi_service.py::dashboard (per-KPI filter)
  → test_parity_the_bi_grant_is_not_a_back_door
  → test_a_kpi_you_may_not_see_is_omitted

mks BI figures re-derived in view files from operational tables
  → FR-BI-005 a KPI names the module it came from
  → BR-BI-001
  → test_parity_every_kpi_declares_the_module_it_came_from
  → test_every_kpi_names_its_module

mks all 41 methods produce one figure for one date range
  → FR-BI-006 a trend is a series
  → GET /api/v1/analytics/trend/?series=…&export=csv
  → frontend/src/app/(app)/analytics/trends/
  → test_parity_a_trend_is_a_series_not_a_single_figure
  → test_a_trend_covers_every_month_including_empty_ones

(no legacy source — legacy had no series, so no gaps to get wrong)
  → FR-BI-007 an empty month is a point, and a rate with no denominator is null
  → BR-BI-004, BR-BI-005
  → test_parity_an_empty_month_is_a_point_not_a_gap
  → test_parity_a_rate_without_a_denominator_is_not_zero
  → test_an_attendance_trend_reports_the_rate_per_month

mks/application/views/BIreports/lsa/attendancevspass.php
  → FR-BI-008 a correlation is reported with its sample size, or not at all
  → BR-BI-006
  → backend/apps/analytics/services/insight_service.py
  → GET /api/v1/analytics/attendance-vs-performance/?export=csv
  → frontend/src/app/(app)/analytics/attendance-performance/
  → test_parity_a_correlation_carries_its_sample_size
  → test_a_small_sample_is_not_reported

(no legacy source — "attendance vs pass rate" invites a causal reading)
  → FR-BI-009 the interpretation describes, and says it describes
  → test_parity_the_analysis_does_not_claim_causation
  → test_the_interpretation_never_claims_causation

(no legacy source — module 6 recorded the same shape in `marks_obtained`)
  → FR-BI-010 a learner with no record is excluded, not counted as zero
  → BR-BI-007
  → test_parity_a_missing_record_is_excluded_not_zeroed
  → test_a_learner_with_no_attendance_is_excluded_not_zeroed

mks views/BIreports/new folder/ (21 files), financial/dashboard/ (4 files)
  → FR-BI-011 one service per question, no alternates
  → test_parity_there_is_no_dead_second_copy_of_the_views

mks BireportsZ.php declaring `class BIIreports`; sidebar → dropoutvswellnessindex
  → FR-BI-012 every endpoint is reachable, and the catalogue walks them
  → backend/apps/reporting/services/catalogue_service.py (BI group added)
  → test_parity_every_endpoint_is_reachable
  → test_parity_the_bi_reports_are_in_the_catalogue

mks 38 raw `$this->db->` queries inside BI view templates
  → FR-BI-013 no BI figure is computed in a template
  → test_parity_no_analytics_view_queries_from_a_template
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Nine reports are one file** ★ | Eight `ipo/*` views plus `financial/invoiced_received.php` are `balanceshe.php` with **two lines** changed. "Profitability Analysis" renders a balance sheet — and, unlike module 26's, a *populated* one | **Deprecate** — three endpoints, three shapes, none of them a balance sheet |
| **Three reports fatal-error** ★ | `financial()`, `outstanding_uniform()`, `fees_uniform()` call `$this->calculate_net_profit()`, defined only as a **private** method on `Balancesheet`. Fatal, after 16 queries. `financial()` is the BI front page | **Deprecate** |
| **2 checks / 41 methods** ★ | And both are the same copy-pasted `balance_fees_report` pair that is also the only check in three other report controllers — **four files, one dead pair** | **Deprecate** — `reporting.bi` on every endpoint |
| **A BI grant that means nothing** ★ | `transaction_report` exists in the database and is never checked | **Improve** — `reporting.bi` opens the dashboard; each figure is filtered again by its own module's permission |
| **25 dead view files** ★ | `new folder/` (21) and `financial/dashboard/` (4), loaded by nothing, some diverged by 1,142 and 1,340 lines from the live copies | **Deprecate** |
| **An unreachable controller** | `BireportsZ.php` declares `class BIIreports` — filename and class never match | **Deprecate** |
| **A dead menu link** | `dropoutvswellnessindex` has no method | **Deprecate** — module 26's catalogue resolves every route |
| **No series anywhere** | All 41 methods take a date range and return one number, so a trend meant running a screen twelve times | **Improve** — monthly series with CSV |
| **38 queries in templates** | Across 37,399 lines of BI view code | **Deprecate** |
| **Copy-paste titles** | `$data['title'] = 'uniform'` on **18 of 41** methods, `'Search Financial'` on 6 | **Deprecate** |
| **Misspelled throughout** | `learnerperfomance` — directory, view paths and loads | **Deprecate** — consistent with `call_dureation`, `no_of_pepple`, `setup_font_office`, `absent_attendence`, `$impairements` |

### Not carried forward

| Legacy | Reason |
|---|---|
| `ipo/*.php`, `financial/invoiced_received.php` | The balance sheet, copy-pasted nine times |
| `Bireports::financial/outstanding_uniform/fees_uniform` | They call a method that does not exist |
| `views/BIreports/new folder/` | A stale fork nothing loads |
| `BireportsZ.php` | Unreachable, and fetches no data |
| The in-view `$this->db->` queries | A template is not a data layer |

### Deferred, with a reason

| Item | Why |
|---|---|
| **Uniform BI** (`uniform/sales`, `stock_alerts`, `stock_value`, `collections`, `invoiced_vs_received`) | Modules 15 and 16 already deliver stock levels, movements, sales and the uniform statement, with real reports and CSV. Rebuilding them as a second BI surface would be the duplication this module exists to remove. The trend series covers the "how is it moving?" question that BI adds |
| **`healthyratingvsaveragescore`** | Needs a health rating. Module 19 built medical alerts and records; there is no rating to correlate against, and inventing one to fill a chart is exactly the mock functionality this rebuild forbids. Recorded as **OQ-12** |
| **`dropoutvswellnessindex`** | Legacy had no method for it, and there is no wellness index and no dropout event in either system. Same reason; same OQ |

### Checked and *not* a defect

`Bireports::profitability()` fetches twelve datasets and passes them to its
view. That looked like the module-26 case of a report fed nothing — it is not;
the data is real. The defect is that the view it feeds is the balance sheet, so
the figures are rendered as assets and liabilities under the title
"Profitability Analysis". Verified before reporting: the report is wrong, not
empty.

Separately, `profitability()` does **not** set `$net_profit` or
`$retained_earnings`, which the copied balance-sheet view reads in six places —
so its equity section silently contributes zero. Only 3 of the 41 methods set
them, and those three are the ones that fatal-error first.

### Deviations from the Blueprint

| # | Blueprint said | Built instead | Why |
|---|---|---|---|
| D-27.1 | Row 29 groups BI with the other reports under one module | BI built as its own app, `apps/analytics` | The roadmap splits 26 and 27, and BI is a different shape: cross-domain aggregates rather than statements from one ledger |
| D-27.2 | — | The BI grant is checked **and then** each figure is filtered by its own module's permission | `reporting.bi` alone must not be a back door to collections and exam results. Legacy checked nothing at all here |
| D-27.3 | — | A correlation below 10 learners is **withheld**, not printed | A coefficient over four learners is noise with a decimal point. Legacy's `attendancevspass` would have drawn it as confidently as one over four hundred |
| D-27.4 | — | The interpretation states that it describes rather than explains | "Attendance vs pass rate" invites a causal reading that the data cannot support |
| D-27.5 | — | Charts are inline SVG, no charting dependency | One series of at most 60 points does not need a library, and every chart is backed by a table carrying the same numbers |
| D-27.6 | — | Uniform BI not rebuilt | Modules 15 and 16 already deliver it. See "Deferred" |
| D-27.7 | — | BI reports added to module 26's catalogue | So a BI menu entry cannot outlive its endpoint either — the defect that produced `dropoutvswellnessindex` |

## Module 28 — System Settings (remainder) / Administration

### ★ The login log records only the sign-ins that worked

```sql
CREATE TABLE `userlog` (
  `id` int(11) NOT NULL,
  `user` varchar(100) DEFAULT NULL,
  `role` varchar(100) DEFAULT NULL,
  `ipaddress` varchar(100) DEFAULT NULL,
  `user_agent` varchar(500) DEFAULT NULL,
  `login_datetime` timestamp NOT NULL DEFAULT current_timestamp()
                   ON UPDATE current_timestamp()
);
```

Nothing records a **failed** attempt — which is the one thing a login log exists
to show. A run of attempts against an account leaves no trace at all.

And the record was built to decay:

* `id int(11) NOT NULL` has **no auto-increment**, and the sample row in the
  production dump carries **`id = 0`**.
* `user varchar(100)` holds an email and `role varchar(100)` a **display name**,
  so renaming a role rewrites what the history appears to say — the module-21
  defect, in the audit trail.
* `login_datetime ... ON UPDATE current_timestamp()` **rewrites itself** whenever
  the row is touched. A login time that changes is not a record of when somebody
  logged in.

### ★ The screen that shows it has no permission check

```php
class Userlog extends Admin_Controller {
    function index() {
        $userlogList = $this->userlog_model->get();
        $data['userlogStaffList']   = $this->userlog_model->getByRoleStaff();
        $data['userlogStudentList'] = $this->userlog_model->getByRole('student');
        $data['userlogParentList']  = $this->userlog_model->getByRole('parent');
        ...
    }
}
```

**0 checks across 2 methods.** Every user's email address, IP address and user
agent, shown to anybody who can reach the admin area — while the `user_log`
permission code exists in `permission_category` and is checked by nothing
(Blueprint §4.4).

### ★ There is no user administration at all

Accounts appear as a side effect of admitting a learner or hiring staff. There
is no screen to create one, assign roles, deactivate one, or reset a password.
And `Staff_model::checkLogin()` does:

```php
$record->roles = array($roles[0]->name => ...);
```

**Only the first role is ever loaded**, so the second a user holds does nothing.
Blueprint §4.2 records the consequence in the live database: Teacher, Accountant
and Librarian carry **zero permission rows** between them and cannot work at
all, and **269 grant rows** point at role ids absent from `roles`.

### ★ The settings tables are not what their names say

```sql
INSERT INTO `payment_methods` (`id`, `payment_methods`, `description`, `active`)
VALUES (3, 'RTGS', 'ZWL-RTGS', 1), (4, 'ZWL', 'ZWL', 1), (5, 'USD', 'USD', 1);
```

**`payment_methods` is a currency list.** `sessions` holds academic years, not
HTTP sessions. `location` carries location, department, designation and
description in one table of `varchar`s, duplicating what module 3 models
properly. And `payment_settings` stores `api_secret_key`, `salt`, `api_password`,
`api_signature` and `api_publishable_key` as plain `varchar(200)` — the same
defect module 25 found in `emailconfig` and `smsconfig`.

### ★ Two schema-wide patterns, now measured

Modules 24 and 25 each found `is_active varchar(255) DEFAULT 'no'` locally, as a
column written on insert and read by nothing. Counted across the whole dump:

* **38 of 159 tables** carry `is_active varchar(255)` — 24% of the schema.
* **48 tables** store `updated_at` as a **`varchar`**, `NOT NULL` with no
  default, so they hold the empty string.
* `languages.is_deleted varchar(10) NOT NULL DEFAULT 'yes'` — a soft-delete flag
  that **defaults to deleted**, so every new language is born removed. The same
  shape as module 15's `is_returned`, inverted at both ends.

```
mks `userlog` — successes only
  → FR-ADM-001 every sign-in attempt is recorded, including the failures
  → BR-ADM-001
  → backend/apps/accounts/models.py::LoginEvent, LoginOutcome
  → backend/apps/accounts/services/auth_service.py::login (all four outcomes)
  → test_parity_a_failed_attempt_is_recorded
  → test_a_failed_login_is_recorded

mks/application/controllers/admin/Userlog.php — 0 checks / 2 methods
mks `user_log` permission code, defined and never checked
  → FR-ADM-002 the log is permissioned
  → backend/apps/accounts/views.py::LoginEventViewSet, AuditEventViewSet
  → GET /api/v1/auth/login-events/, /audit-events/
  → frontend/src/app/(app)/admin/audit-log/
  → test_parity_the_login_log_is_permissioned
  → test_a_teacher_cannot_read_the_login_log

mks `userlog.user varchar(100)`, `.role varchar(100)`
  → FR-ADM-003 an identity is a key, not a name string
  → test_parity_an_identity_is_a_key_not_a_name_string

mks `login_datetime ... ON UPDATE current_timestamp()`
  → FR-ADM-004 a log entry never rewrites itself
  → BR-ADM-002
  → test_parity_the_timestamp_cannot_rewrite_itself

mks `userlog.id int(11)` with no auto-increment; sample row `id = 0`
  → FR-ADM-005 the log has a real primary key
  → test_parity_the_log_has_a_real_primary_key

(no legacy source — the question could not be asked)
  → FR-ADM-006 usernames with repeated failures are reportable
  → backend/apps/accounts/services/audit_service.py::failed_attempts
  → GET /api/v1/auth/login-events/failed/?threshold=
  → test_parity_repeated_failures_are_reportable

mks `Staff_model::checkLogin()` — `array($roles[0]->name => ...)`
  → FR-ADM-007 a user holds every role they were given
  → backend/apps/accounts/services/user_admin_service.py::set_roles
  → POST /api/v1/auth/users/{id}/roles/
  → frontend/src/app/(app)/admin/users/
  → test_parity_a_user_holds_every_role_they_were_given

(no legacy source — there was no user administration screen)
  → FR-ADM-008 a user is deactivated, never deleted
  → BR-ADM-004
  → POST /api/v1/auth/users/{id}/deactivate/
  → test_parity_a_user_is_deactivated_not_deleted
  → test_a_user_cannot_be_deleted_through_the_api

(no legacy source)
  → FR-ADM-009 nobody can remove their own administrative access
  → BR-ADM-005
  → test_parity_nobody_can_lock_themselves_out
  → test_you_cannot_deactivate_yourself

mks — nothing recorded who was given what
  → FR-ADM-010 every change to who can do what is recorded
  → BR-ADM-006
  → backend/apps/accounts/models.py::AuditEvent, AuditAction
  → GET /api/v1/auth/audit-events/
  → test_parity_a_grant_change_is_recorded

mks Teacher/Accountant/Librarian with zero permission rows, invisibly
  → FR-ADM-011 an account with no role is visible as such
  → GET /api/v1/auth/users/summary/
  → test_parity_an_account_with_no_roles_is_visible
  → test_a_user_with_no_roles_is_flagged

mks `payment_methods` holding RTGS / ZWL / USD
  → FR-ADM-012 a payment method is a settlement type; a currency is a currency
  → test_parity_payment_methods_are_not_a_currency_list

mks `payment_settings.api_secret_key/salt/api_password/api_signature`
  → FR-ADM-013 no credential is stored in the database
  → BR-MSG-008 (module 25, applied again)
  → test_parity_credentials_are_not_stored_in_the_database

mks `is_active varchar(255)` on 38 of 159 tables
  → FR-ADM-014 a flag is a boolean
  → test_parity_a_flag_is_a_boolean_not_a_varchar_255

mks `updated_at varchar` on 48 tables
  → FR-ADM-015 a timestamp is a timestamp
  → test_parity_a_timestamp_is_a_timestamp

mks `languages.is_deleted varchar(10) NOT NULL DEFAULT 'yes'`
  → FR-ADM-016 a record is not born deleted
  → test_parity_a_soft_delete_flag_does_not_default_to_deleted
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Successes only** ★ | `userlog` records no failed sign-in, so a run of attempts against an account leaves no trace | **Deprecate** — every outcome recorded |
| **No check on the log** ★ | `admin/Userlog.php` — **0 checks / 2 methods** — shows every user's email, IP and user agent; `user_log` is defined in the DB and checked by nothing | **Deprecate** — `administration.audit_log` |
| **A timestamp that rewrites itself** ★ | `login_datetime ... ON UPDATE current_timestamp()` | **Deprecate** — `auto_now_add`, never `auto_now` |
| **No primary key** | `id int(11)` with no auto-increment; the sample row is `id = 0` | **Deprecate** |
| **Name strings as identities** | `user varchar(100)`, `role varchar(100)` — renaming a role rewrites history | **Deprecate** — foreign keys |
| **Only the first role loads** ★ | `array($roles[0]->name => ...)`, so a second role does nothing | **Deprecate** — every role applies |
| **No user administration** ★ | No screen to create, deactivate, re-role or reset. Teacher, Accountant and Librarian sat on **zero** permission rows | **Improve** — a real administration surface, and a count of accounts with no role |
| **No record of grants** ★ | Nothing anywhere recorded who was given what | **Improve** — `AuditEvent` |
| **269 orphaned grant rows** | Pointing at role ids absent from `roles` | **Deprecate** — a real foreign key |
| **`payment_methods` is a currency list** ★ | It holds `RTGS`, `ZWL`, `USD` | **Deprecate** — module 8 owns currencies; the method stays a settlement type |
| **Credentials in the database** ★ | `payment_settings.api_secret_key`, `.salt`, `.api_password`, `.api_signature` in plain `varchar(200)` | **Deprecate** — environment only, as module 25 |
| **`is_active varchar(255)`** ★ | On **38 of 159 tables**, written on insert and read by nothing | **Deprecate** — booleans |
| **`updated_at varchar`** ★ | On **48 tables**, `NOT NULL` with no default, so it holds `''` | **Deprecate** — real timestamps |
| **Born deleted** | `languages.is_deleted varchar(10) DEFAULT 'yes'` | **Deprecate** |
| **`sessions` is not sessions** | It holds academic years | **Deprecate** — `AcademicYear` (module 1) |
| **`location` is three tables in one** | Location, department, designation and description as `varchar`s | **Deprecate** — `Department` and `Designation` (module 3) |

### Not carried forward

| Legacy | Reason |
|---|---|
| `userlog` | Successes only, no key, mutable timestamp, unguarded screen |
| `payment_methods` | A currency list under the wrong name |
| `payment_settings` | Credentials do not belong in the database |
| `sessions`, `location` | Already modelled properly in modules 1 and 3 |
| `languages` | See OQ-9 — no answer yet on whether multi-language is required |

### Deferred, with a reason

| Item | Why |
|---|---|
| **Languages / RTL** | **OQ-9** is still unanswered. Building a translation surface before knowing whether the school needs one would be scope invented rather than delivered |
| **Payment gateway settings** | **OQ-8** asks which of the five vendored gateways are actually live. The credentials belong in the environment either way, as module 25 established; the operational settings wait on the answer |
| **Backup & restore** (`administration.backup`) | The permission code exists and is seeded. A database backup is a **deployment** concern — it belongs with the production-readiness phase, where the storage target, retention and restore drill are decided together, not as a button in the app |

### Checked and *not* a defect

`administration.audit_log` is granted `RW` to the admin role by the
`administration.*` wildcard, which nominally includes `add` and `change`. Both
viewsets are `ReadOnlyModelViewSet`, so those grants reach no endpoint and the
log stays append-only. Verified rather than assumed: `POST` to either collection
returns 405.

### Deviations from the Blueprint

| # | Blueprint said | Built instead | Why |
|---|---|---|---|
| D-28.1 | Row 30 lists 11 tables for System Settings | Most were already built | Modules 1, 3 and 8 delivered academic years, terms, departments, designations and currencies; module 9 finance settings; module 25 channel settings. Module 28 built what was left: **user administration** and the **audit log**, both of which were `planned: true` placeholders in the navigation |
| D-28.2 | — | The audit log records **security acts**, not every field change | Every business record already carries `created_by`, `updated_by` and its own history — a payment knows who took it, a journal entry knows who posted it. A second log duplicating that would create two answers to one question. What no record carries is who was given the *ability*, and that is what this log is for |
| D-28.3 | — | `administration.user` gains an `approve` action, granted to the admin role | Deactivating an account and setting somebody's password are the two acts that most change who can do what. The wildcard `administration.*: RW` does not include `approve`, so the role gets it explicitly |
| D-28.4 | — | `X-Forwarded-For` is only trusted when `USE_X_FORWARDED_FOR` is set | A client can send the header itself and would otherwise choose what the log says about them |
| D-28.5 | — | Clearing a lockout does not clear `last_login_ip` | `User.reset_failed_logins()` defaults its `ip` argument to None, so calling it from an administrative action would erase where the user last signed in from |
| D-28.6 | — | A user created without a password has an **unusable** password | Better than inventing one and emailing it. The account exists and a reset must be issued before anyone can sign in |

## Module 29 — Public Website / CMS

This is the only part of the system serving **anonymous** traffic, so OQ-3 set
its threat model: a public read path must not reach learner or financial data.

### ★ An unpublished page is publicly readable

`Cms_page_model::getBySlug()` serves every public URL (`page/(:any)`), and it is
this:

```php
public function getBySlug($slug = null) {
    $this->db->select()->from('front_cms_pages');
    if ($slug != null) {
        $this->db->where('slug', $slug);
    }
    $query = $this->db->get();
    ...
}
```

There is **no filter on `publish`**. The column exists on the table, the admin
screen toggles it, and the public reader ignores it entirely — so a draft is
served to anyone who knows or guesses its slug. Nothing in either CMS model
mentions `publish` at all.

That is module 24's dead `contents.is_active` and module 25's unread
`publish_date` for the third time: a "should this be visible?" flag that nothing
consults. Here it is on the anonymous-facing surface.

### ★ The public contact form writes into the Front Office registers

`Welcome::page()` takes an anonymous POST and calls, directly:

```php
if ($record['form_name'] == 'contact_us') {
    $cont_data = array('name' => ..., 'source' => 'Online', ...);
    $visitor_id = $this->Visitors_model->add($cont_data);
}
if ($record['form_name'] == 'complain') {
    $complaint_data = array('complaint_type' => 'General', 'source' => 'Online', ...);
    $complaint_id = $this->complaint_Model->add($complaint_data);
}
```

Rows inserted into module 23's `visitors_book` and `complaint` — the school's
**internal** registers — by unauthenticated internet traffic. No rate limit, no
verification, no moderation. A script fills both registers in a minute, and a
member of staff opening the visitor book finds it full of whatever was sent.

### ★ An unknown page URL is a fatal error, not a 404

```php
$page = $this->cms_page_model->getBySlug($slug);
if (!$page) {
    $this->data['page'] = $this->cms_page_model->getBySlug('404-page');
} else {
    $this->data['page'] = $this->cms_page_model->getBySlug($slug);
}

if ($page['is_homepage']) {          // $page is FALSE on the branch above
    redirect('frontend');
}
```

The 404 handling is written and then defeated on the very next line: `$page` is
falsy exactly when the fallback was needed, and it is subscripted immediately.
`strpos($page['description'], ...)` twelve lines later does it again.
`read($slug)` performs no existence check at all before `$page['sidebar']`.

The `else` branch also re-runs `getBySlug($slug)` for a row it already holds.

### ★ The schema

`front_cms_pages.slug varchar(200) DEFAULT NULL` has **no unique constraint**,
so two pages can claim one public URL and the database decides which is served.
`publish_date date NOT NULL` has no default and holds **`'0000-00-00'`** on the
live Home page row. `is_homepage int(1)` lets any number of pages claim to be
the home page. And the table carries **both** `publish int(10)` and
`is_active varchar(10) DEFAULT 'no'` — one read, one dead.

### ★ The admin gaps

`Menus::updateMenu()` — the method that **saves** the public navigation — is
gated on **`can_view`**, the weakest flag there is. `Menus::additem()`,
`deleteMenuItem()` and `delete_image()` have **no check at all**. And
`Events::ajaxupload()` is an unguarded multi-file upload:

```php
function ajaxupload() {
    if (isset($_FILES['files']) && !empty($_FILES['files'])) {
        ...
        $data = array('program_id' => $this->input->post('record_id'), ...);
        $insert_id = $this->cms_program_model->addImage($data);
```

No permission check, and `program_id` comes straight from POST with no check
that the program exists or that the caller may touch it.

### Checked and *not* a defect — the exception worth naming

The CMS admin is the **best-wired permission area in the codebase**. All seven
codes — `banner_images`, `event`, `gallery`, `media_manager`, `menus`, `notice`,
`pages` — **exist in `permission_category`** as rows 61-67 under group 16, and
every front controller uses its own rather than borrowing. That is the opposite
of §4.3's 47 controllers borrowing Academics `class`, and the opposite of
modules 21 and 22, whose codes were absent from the database.

Rows 61-63 carry `can_edit = 0`, which looked like modules 21/22's "checked but
absent" defect. It is not: `Menus`, `Media` and `Banner` never call
`can_edit`. Verified before reporting.

Separately, `Front_Controller` loads `getSchoolDetail()` on every anonymous
request, and that query explicitly selects `bank_details1`, `bank_details2` and
`bank_details3` — the school's banking details, placed in the scope of a public
page render. **The bundled theme does not print them**, so this is not a live
leak. It is one template edit away from being one, and is recorded as a latent
exposure rather than claimed as an active one.

```
mks/application/models/Cms_page_model.php::getBySlug — no publish filter
  → FR-WEB-001 the public reader serves published content only
  → BR-WEB-001
  → backend/apps/website/models.py::PublishableQuerySet.live
  → backend/apps/website/services/content_service.py::live_pages, live_posts
  → GET /api/v1/website/public/pages/{slug}/
  → test_parity_the_public_reader_honours_the_publish_state
  → test_a_draft_page_is_a_404

mks `front_cms_pages.publish int(10)` + `is_active varchar(10)`
  → FR-WEB-002 one flag decides visibility
  → test_parity_one_flag_decides_visibility_not_two

mks `publish_date date NOT NULL` = '0000-00-00' on the live Home row
  → FR-WEB-003 a publish window with real dates, honoured
  → test_parity_the_publish_window_is_honoured
  → test_a_future_page_is_not_yet_served

mks/application/controllers/Welcome.php::page — $page['is_homepage'] on false
mks Welcome::read — no existence check
  → FR-WEB-004 an unknown slug is a 404
  → BR-WEB-004
  → test_parity_an_unknown_slug_is_a_404
  → test_parity_reading_an_unknown_post_is_a_404

mks Welcome::page — Visitors_model->add(), complaint_Model->add() from anon POST
  → FR-WEB-005 a public submission reaches a moderated queue, never a register
  → BR-WEB-003
  → backend/apps/website/models.py::ContactMessage
  → backend/apps/website/services/contact_service.py::submit, accept
  → POST /api/v1/website/public/contact/
  → frontend/src/app/(app)/website/messages/
  → test_parity_a_submission_reaches_no_staff_register
  → test_parity_only_a_named_person_creates_the_record

mks — no rate limit of any kind on that form
  → FR-WEB-006 the public form is rate limited, twice over
  → backend/apps/website/views.py::PublicContactView (ScopedRateThrottle)
  → backend/apps/website/models.py::WebsiteSettings.contact_rate_limit_per_hour
  → test_parity_the_form_is_rate_limited

mks — no address recorded on a public submission
  → FR-WEB-007 a submission is traceable
  → test_parity_a_submission_is_traceable

mks `front_cms_pages.slug varchar(200)` with no unique constraint
  → FR-WEB-008 a slug identifies exactly one page
  → BR-WEB-002
  → test_parity_a_slug_identifies_one_page

mks `is_homepage int(1)` with nothing enforcing one
  → FR-WEB-009 exactly one page is the home page
  → backend/apps/website/services/content_service.py::set_home_page
  → test_parity_one_page_is_the_home_page

mks/application/core/MY_Controller.php::Front_Controller — getSchoolDetail()
  selecting bank_details1/2/3 into every anonymous request
  → FR-WEB-010 a public response carries website fields only
  → backend/apps/website/serializers.py::PublicSettingsSerializer
  → test_parity_no_school_settings_reach_a_public_response
  → test_parity_the_public_serializers_expose_only_website_fields

(OQ-3's threat model)
  → FR-WEB-011 no public path reaches learner or financial data
  → test_parity_the_public_cannot_reach_internal_endpoints

mks/application/controllers/admin/front/Menus.php::updateMenu gated on can_view
mks ::additem, ::deleteMenuItem, ::delete_image unguarded
  → FR-WEB-012 saving the navigation is permissioned
  → backend/apps/website/views.py::MenuItemViewSet (website.menu)
  → test_parity_saving_the_navigation_needs_more_than_view

mks/application/controllers/admin/front/Events.php::ajaxupload — no check,
  program_id from POST
  → FR-WEB-013 an upload is permissioned and belongs to a real post
  → backend/apps/website/models.py::PostImage
  → test_parity_an_upload_is_permissioned

(no legacy source — publishing was a field edit)
  → FR-WEB-014 publishing is its own act, needing `approve`
  → test_parity_publishing_needs_approve
  → test_the_state_cannot_be_set_by_a_patch

mks — seven CMS codes, all present in permission_category, none borrowed
  → FR-WEB-015 the module keeps its own codes
  → test_parity_the_cms_permission_codes_were_the_best_wired_in_mks
```

### Legacy defects found in this module

| # | Legacy behaviour | Decision |
|---|---|---|
| **Drafts are public** ★ | `getBySlug()` has no `publish` filter, so an unpublished page is served to anyone who knows its slug | **Deprecate** — one queryset decides what is live, and every public read goes through it |
| **The public form writes to staff registers** ★ | `Welcome::page()` calls `Visitors_model->add()` and `complaint_Model->add()` from an anonymous POST | **Deprecate** — a moderated queue; only a named person's acceptance creates a Front Office record |
| **No rate limit** ★ | On a form that wrote into staff tables | **Improve** — a DRF scoped throttle and a per-address hourly ceiling the school sets |
| **A 404 that fatals** ★ | `$page['is_homepage']` on the falsy `$page`, one line after handling it | **Deprecate** — a 404 is a status code |
| **`read($slug)` unchecked** | No existence check before `$page['sidebar']` | **Deprecate** |
| **Slug not unique** ★ | `varchar(200) DEFAULT NULL`, so two pages can claim one URL | **Deprecate** — unique, enforced by the database |
| **Any number of home pages** | `is_homepage int(1)` with nothing enforcing one | **Deprecate** — a partial unique constraint |
| **Two liveness flags** | `publish int(10)` and `is_active varchar(10)` — one read, one dead | **Deprecate** — one `state` |
| **Zero date live in the data** | `publish_date = '0000-00-00'` on the Home page row | **Deprecate** |
| **Navigation saved on `can_view`** ★ | `Menus::updateMenu()` — the method that saves it | **Deprecate** — `website.menu` with `change` |
| **Unguarded menu writes** | `additem()`, `deleteMenuItem()`, `delete_image()` | **Deprecate** |
| **Unguarded upload** ★ | `Events::ajaxupload()` — no check, `program_id` from POST | **Deprecate** |
| **School settings in a public render** | `getSchoolDetail()` selects `bank_details1/2/3` into every anonymous request | **Deprecate** — recorded as latent, not a live leak; the data is simply never in scope here |
| **A `404-page` row** | A database row existing because the controller could not produce a 404 | **Deprecate** |

### Not carried forward

| Legacy | Reason |
|---|---|
| `Cms_page_model::getBySlug()` | Serves drafts |
| `Welcome::page()`'s form handling | An anonymous write into staff registers |
| The `404-page` and `complain` rows | A 404 is a status code; a submission is a queued message |
| `[form-builder:NAME]` in page content | A config lookup keyed by a string parsed out of editable page text |

### Deferred, with a reason

| Item | Why |
|---|---|
| **A rendered public site** | This module delivers the **content API** and the screens that manage it. Which front end renders it — a Next.js public route, a static generator, or a designer's template — is a presentation decision that does not change the data or its guarantees, and the API is complete and tested either way. The staff-facing app has no anonymous surface, so publishing a public renderer is a separate deployment question that belongs with production readiness |
| **Media library / banner images** | Legacy's `Media` and `Banner` controllers manage a file library. `PostImage` covers images on content; a general asset library is worth building when there is a renderer asking for one |

### Deviations from the Blueprint

| # | Blueprint said | Built instead | Why |
|---|---|---|---|
| D-29.1 | OQ-3: "a public read path must not reach learner or financial data" | A **public/admin split in the URL**, with public serializers carrying website fields only, and a test walking the internal endpoints anonymously | The boundary should be visible in the router, not just intended |
| D-29.2 | — | The contact form writes to a **queue**, not to the Front Office | Legacy's anonymous POST created rows in `visitors_book` and `complaint` directly. Making acceptance a permissioned act by a named person is the whole fix |
| D-29.3 | — | Rate limited twice: a DRF throttle **and** a per-address ceiling in settings | The throttle protects the endpoint; the setting lets a school tighten it without a deploy |
| D-29.4 | — | Publishing needs `approve` | Putting something in front of the public is a different act from drafting it, and legacy's public reader ignored the flag entirely |
| D-29.5 | — | The menu omits items pointing at unpublished pages | A menu entry to a draft is a public link to a 404 — module 26's Fixed Assets Reports defect, prevented in the data rather than discovered by a visitor |
| D-29.6 | — | `WebsiteSettings` holds no school data | Legacy put the school's bank details in the scope of every anonymous page render |
