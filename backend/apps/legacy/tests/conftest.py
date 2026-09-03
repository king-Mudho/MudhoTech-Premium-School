"""
A small, complete legacy school.

Everything here is shaped like the live `melsoftzimco_mksec` data rather than
like an ideal database: `is_active` is the string `'no'` on the current session,
`student_fees_master.amount` is `0.00`, `exams.sesion_id` is `0`, and the money
is JSON in a text column.
"""

import pytest

from apps.legacy.sources import DictSource

#: One learner, one staff member, one exam, one invoice, one payment — with
#: every legacy quirk the loaders have to survive.
LEGACY = {
    "sch_settings": [{"id": 1, "name": "Test School", "session_id": 26}],
    "sessions": [
        {"id": 26, "session": "2025", "is_active": "no"},
        # The vendor seeds sessions years ahead; the migration must not pick one.
        {"id": 30, "session": "2029-30", "is_active": "no"},
    ],
    "classes": [{"id": 1, "class": "Form 1", "is_active": "yes"}],
    "sections": [{"id": 1, "section": "A", "is_active": "yes"}],
    "class_sections": [
        {"id": 1, "class_id": 1, "section_id": 1, "is_active": "yes"}
    ],
    "subjects": [
        {"id": 8, "name": "Mathematics", "code": "MAT", "type": "Theory",
         "is_active": "yes"}
    ],
    "department": [{"id": 2, "department_name": "Sciences", "is_active": "1"}],
    "staff_designation": [{"id": 3, "designation": "Teacher", "is_active": "1"}],
    "categories": [{"id": 1, "category": "General", "is_active": "yes"}],
    "feecategory": [],
    "feetype": [
        {"id": 1, "feecategory_id": 0, "type": "Levy", "code": "LEVY",
         "is_active": "yes", "description": ""},
        {"id": 2, "feecategory_id": 0, "type": "Tuition", "code": "TUI",
         "is_active": "yes", "description": ""},
    ],
    "school_houses": [{"id": 1, "house_name": "Blue", "description": "",
                       "is_active": "1"}],
    "students": [
        {
            "id": 1, "admission_no": "ADM001", "firstname": "Tendai",
            "lastname": "Moyo", "dob": "2010-05-04", "gender": "Male",
            "admission_date": "2025-01-10", "category_id": 1,
            "school_house_id": 1, "mobileno": "0771234567", "email": "NA",
            "blood_group": "", "religion": "", "current_address": "12 Main St",
            "permanent_address": "", "previous_school": "", "note": "",
            "is_active": "", "disable_at": None,
            "guardian_is": "father",
            "father_name": "Farai Moyo", "father_phone": "0779999999",
            "father_occupation": "Driver", "father_email": "",
            "mother_name": "Farai Moyo", "mother_phone": "0779999999",
            "mother_occupation": "", "mother_email": "",
            "guardian_name": "", "guardian_phone": "", "guardian_occupation": "",
            "guardian_email": "", "guardian_address": "", "guardian_relation": "",
        }
    ],
    "staff": [
        {
            "id": 51, "employee_id": "EMP01", "department": 2, "designation": 3,
            "name": "Rudo", "surname": "Chikafu", "dob": "1990-01-01",
            "gender": "Female", "marital_status": "divorced",
            "date_of_joining": "2024-01-08", "date_of_leaving": None,
            "contact_no": "0712000000", "emergency_contact_no": "",
            "email": "rudo@example.com", "qualification": "BSc",
            "work_exp": "5 years", "local_address": "", "permanent_address": "",
            "note": "", "contract_type": "Permanent", "is_active": 1,
            # Plain text, as legacy stores it. Nothing may carry this across.
            "password": "letmein",
        }
    ],
    "roles": [
        {"id": 2, "name": "Teacher", "slug": "teacher", "is_active": 1,
         "is_system": 0, "is_superadmin": 0}
    ],
    "staff_roles": [{"id": 1, "role_id": 2, "staff_id": 51, "is_active": 1}],
    "users": [
        {"id": 9, "user_id": 51, "username": "rudo", "password": "letmein",
         "role": "staff", "is_active": "yes"}
    ],
    "roles_permissions": [
        {"id": 1, "role_id": 2, "perm_cat_id": 5, "can_view": 1}
    ],
    "student_session": [
        {"id": 100, "session_id": 26, "student_id": 1, "class_id": 1,
         "section_id": 1, "is_active": "yes", "created_at": "2025-01-10 08:00:00"}
    ],
    "teacher_subjects": [
        {"id": 6, "session_id": 26, "class_section_id": 1, "subject_id": 8,
         "teacher_id": 51, "description": "", "is_active": "no"}
    ],
    "class_teacher": [{"id": 1, "class_id": 1, "staff_id": 51, "section_id": 1}],
    # `sesion_id` is 0 — the live shape. The year has to come from the schedules.
    "exams": [{"id": 3, "name": "Mid Term Exams", "sesion_id": 0, "note": "",
               "is_active": "no"}],
    "exam_schedules": [
        {"id": 1, "session_id": 26, "exam_id": 3, "teacher_subject_id": 6,
         "date_of_exam": "2025-07-25", "start_to": "12:00 AM",
         "end_from": "04:15 PM", "room_no": "23", "full_marks": 100,
         "passing_marks": 54, "note": "", "is_active": "no"}
    ],
    "exam_results": [
        {"id": 1, "attendence": "1", "exam_schedule_id": 1, "student_id": 1,
         "get_marks": "72.00", "note": "", "is_active": "no"}
    ],
    "fee_groups": [
        {"id": 1, "name": "Form 1 Fees", "is_system": 0, "description": "",
         "is_active": "yes"}
    ],
    "fee_session_groups": [
        {"id": 1, "fee_groups_id": 1, "session_id": 26, "is_active": "yes"}
    ],
    "fee_groups_feetype": [
        {"id": 1, "fee_session_group_id": 1, "fee_groups_id": 1, "feetype_id": 1,
         "session_id": 26, "due_date": "2025-02-01", "amount": "50.00",
         "is_active": "yes", "routes": 0},
        {"id": 2, "fee_session_group_id": 1, "fee_groups_id": 1, "feetype_id": 2,
         "session_id": 26, "due_date": "2025-02-01", "amount": "375.00",
         "is_active": "yes", "routes": 0},
    ],
    # amount 0.00 — the live shape. The charge lives in the price list.
    "student_fees_master": [
        {"id": 59, "is_system": 0, "student_session_id": 100,
         "fee_session_group_id": 1, "amount": "0.00", "is_active": "",
         "created_at": "2025-02-01 09:00:00", "invoice": "59"}
    ],
    "student_fees_deposite": [
        {
            "id": 1, "student_fees_master_id": 59, "student_group_id": 0,
            "fee_groups_feetype_id": 1,
            "amount_detail": (
                '{"1":{"amount":"80","date":"2025-02-17","amount_discount":"0",'
                '"amount_fine":"0","description":"","payment_mode":"ECOCASH USD",'
                '"invoice":"59","inv_no":1}}'
            ),
            "receipt": "REC0001", "is_active": "",
            "created_at": "2025-02-17 08:28:52", "invoice": "59",
            "transfer": 0, "cashbook": 0,
        }
    ],
}


@pytest.fixture
def legacy():
    """The whole small school, as a source."""
    return DictSource(LEGACY, label="test-school.sql")


@pytest.fixture
def legacy_factory():
    """Build a source from `LEGACY` with some tables replaced."""

    def build(**overrides):
        tables = {name: list(rows) for name, rows in LEGACY.items()}
        tables.update(overrides)
        return DictSource(tables, label="test-school.sql")

    return build
