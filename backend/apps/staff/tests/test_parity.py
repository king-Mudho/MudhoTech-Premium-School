"""
Functional parity — Protocol Step 7.

Measured against the recorded decision per rule (docs/TRACEABILITY.md).

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong or absent
  DEPRECATE — legacy behaviour deliberately not carried forward

Legacy sources re-read during Step 1:
  mks/application/controllers/admin/Staff.php
  mks/application/models/Staff_model.php · Staffroles_model.php
  mks/  DB: staff (47 cols) · department · fd_department · staff_designation · staff_roles
"""

import pytest
from django.db.utils import IntegrityError

from apps.staff.models import Department, Designation, StaffProfile
from apps.staff.services import staff_service


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_employee_id_uniqueness_preserved(staff):
    """
    PRESERVE — BR-STF-001.
    Legacy `staff` carried `UNIQUE KEY employee_id` — one of the very few real
    constraints in that schema. Kept.
    """
    with pytest.raises(IntegrityError):
        StaffProfile.objects.create(user=staff.user, employee_id=staff.employee_id)


@pytest.mark.django_db
def test_parity_staff_have_a_login_preserved(staff):
    """
    PRESERVE — BR-STF-003.
    Legacy staff authenticated against `staff.password` (bcrypt — correct there)
    and also carried a `user_id`. Here there is exactly one account per staff
    member, in the single user table.
    """
    assert staff.user is not None
    assert staff.user.user_type == "staff"


@pytest.mark.django_db
def test_parity_departments_and_designations_are_lookups_preserved(
    department, designation
):
    """
    PRESERVE (intent) — legacy had `department` and `staff_designation` lookup
    tables. The concept is kept; see the IMPROVE test for how they were wired.
    """
    assert Department.objects.filter(pk=department.pk).exists()
    assert Designation.objects.filter(pk=designation.pk).exists()


@pytest.mark.django_db
def test_parity_deactivating_staff_preserved(staff):
    """
    PRESERVE (intent) — legacy had a 'disable staff' action flipping
    `staff.is_active`. Same outcome; the login handling is the improvement.
    """
    staff_service.set_staff_active(staff=staff, is_active=False)
    staff.refresh_from_db()
    assert staff.is_active is False


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_department_is_a_real_foreign_key(staff, department):
    """
    IMPROVE — BR-STF-002. The clearest data-integrity defect in this module.

    Legacy `staff.department` and `staff.designation` were `varchar(100)` holding
    the lookup id AS A STRING, with no constraint. Worse, the form's placeholder
    option was never excluded, so the literal string 'select' was written to the
    database — live staff rows read department='select', designation='select'.
    """
    assert staff.department_id == department.pk
    # A non-existent department cannot be referenced at all.
    with pytest.raises(ValueError):
        StaffProfile(user=staff.user, employee_id="X1", department="select")


@pytest.mark.django_db
def test_parity_missing_department_is_null_not_a_sentinel(seeded):
    """
    IMPROVE — BR-STF-002. Legacy's 'select' placeholder becomes an honest NULL,
    so "has no department" is representable and queryable.
    """
    staff = staff_service.onboard_staff(first_name="No", last_name="Dept")
    assert staff.department is None
    assert StaffProfile.objects.filter(department__isnull=True).count() == 1


@pytest.mark.django_db
def test_parity_all_roles_resolve(staff, seeded):
    """
    IMPROVE — BR-STF-004.
    Legacy `Staff_model::checkLogin()` set
    `$record->roles = array($roles[0]->name => $roles[0]->role_id)` — only the
    first role, despite `staff_roles` being a real many-to-many with 66 rows in
    production. A staff member who was both Teacher and HR Officer lost one.
    """
    staff_service.assign_roles(
        user_account=staff.user, role_codes=["teacher", "hr_officer"]
    )
    permissions = staff.user.get_permission_map()
    assert "examinations.mark" in permissions
    assert "payroll.payslip" in permissions


@pytest.mark.django_db
def test_parity_leaving_date_is_nullable(staff):
    """
    IMPROVE — BR-STF-005.
    Legacy `date_of_leaving` was `date NOT NULL`, so every serving staff member
    carried MySQL's zero-date '0000-00-00' — a value that is not a real date and
    breaks any comparison.
    """
    assert staff.left_on is None
    staff_service.set_staff_active(staff=staff, is_active=False)
    staff.refresh_from_db()
    assert staff.left_on is not None


@pytest.mark.django_db
def test_parity_deactivating_also_disables_the_login_is_new(staff):
    """
    IMPROVE — BR-STF-006. Legacy left the account able to sign in after the
    staff record was disabled.
    """
    staff_service.set_staff_active(staff=staff, is_active=False)
    staff.user.refresh_from_db()
    assert staff.user.is_active is False


@pytest.mark.django_db
def test_parity_documents_are_unlimited(staff):
    """
    IMPROVE — BR-STF-007.
    Legacy had four FIXED slots on the staff row: resume, joining_letter,
    resignation_letter, and a single other_document_name/file pair.
    """
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.staff.models import StaffDocument

    for i in range(5):
        StaffDocument.objects.create(
            staff=staff, title=f"Doc {i}", file=SimpleUploadedFile(f"{i}.pdf", b"x")
        )
    assert staff.documents.count() == 5


@pytest.mark.django_db
def test_parity_staff_soft_delete_is_new(staff):
    """
    IMPROVE. Legacy deletes were hard DELETEs with no foreign keys, orphaning
    payroll, attendance and subject allocations.
    """
    pk = staff.pk
    staff.delete()
    assert StaffProfile.all_objects.filter(pk=pk).exists()


# =============================================================== DEPRECATE


@pytest.mark.django_db
def test_parity_salary_and_banking_are_not_in_this_module():
    """
    DEPRECATE / DEFER — BR-STF-008.

    Legacy `staff` carried `basic_salary` as **varchar(200)**, plus payscale,
    account_title, bank_account_no, bank_name and bank_branch. Salary and banking
    belong to Payroll, where money is MoneyField (NUMERIC(18,4)). Modelling them
    here would pre-empt that design and repeat the varchar-money mistake.
    """
    fields = {f.name for f in StaffProfile._meta.get_fields()}
    for deferred in (
        "basic_salary",
        "payscale",
        "account_title",
        "bank_account_no",
        "bank_name",
        "bank_branch",
    ):
        assert deferred not in fields


@pytest.mark.django_db
def test_parity_country_specific_fields_are_not_reproduced():
    """
    DEPRECATE — BR-STF-009.
    `epf_no` (Indian Employees' Provident Fund) and `ifsc_code` (an Indian bank
    routing code) are remnants of the codebase this was forked from, exactly as
    in Learners. Flag to the owner if either was repurposed.
    """
    fields = {f.name for f in StaffProfile._meta.get_fields()}
    assert "epf_no" not in fields
    assert "ifsc_code" not in fields


@pytest.mark.django_db
def test_parity_second_department_table_is_not_reproduced():
    """
    DEPRECATE. Legacy had TWO unrelated department tables: `department`
    (INFANT DEPARTMENT, CLEANING DEPARTMENT…) used by staff, and `fd_department`
    (Canteen, Computer Science, Sports) used elsewhere. One Department model
    here; if the second list is genuinely a different concept it needs its own
    name, not a duplicate table.
    """
    from django.apps import apps

    model_names = {m.__name__ for m in apps.get_app_config("staff").get_models()}
    assert "FdDepartment" not in model_names
    assert model_names & {"Department"}
