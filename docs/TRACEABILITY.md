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
| `academics.promotion` permission | Deferred to Module 2 (Learners) — promotion moves enrolment records, which do not exist yet |
