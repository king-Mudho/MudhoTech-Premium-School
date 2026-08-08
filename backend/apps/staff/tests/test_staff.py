"""Staff onboarding and lifecycle — BR-STF-001..007."""

import pytest
from django.db import transaction
from django.db.utils import IntegrityError

from apps.accounts.models import Role
from apps.staff.models import Department, Designation, StaffProfile
from apps.staff.services import staff_service


# ---------------------------------------------------------------- BR-STF-001


@pytest.mark.django_db
def test_employee_id_is_unique(staff):
    """BR-STF-001 (Preserve): legacy did have UNIQUE KEY employee_id."""
    with pytest.raises(IntegrityError):
        StaffProfile.objects.create(
            user=staff.user, employee_id=staff.employee_id
        )


@pytest.mark.django_db
def test_employee_id_is_allocated_from_a_sequence(seeded):
    """Legacy required it to be typed by hand."""
    first = staff_service.onboard_staff(first_name="A", last_name="One")
    second = staff_service.onboard_staff(first_name="B", last_name="Two")
    assert first.employee_id.startswith("EMP")
    assert first.employee_id != second.employee_id


@pytest.mark.django_db
def test_explicit_employee_id_is_respected(seeded):
    staff = staff_service.onboard_staff(
        first_name="C", last_name="Three", employee_id="V2941Z"
    )
    assert staff.employee_id == "V2941Z"


@pytest.mark.django_db
def test_duplicate_employee_id_is_refused(seeded, staff):
    with pytest.raises(staff_service.StaffError) as exc:
        staff_service.onboard_staff(
            first_name="D", last_name="Four", employee_id=staff.employee_id
        )
    assert exc.value.code == "employee_id_taken"


# ---------------------------------------------------------------- BR-STF-002


@pytest.mark.django_db
def test_department_and_designation_are_real_foreign_keys(staff, department, designation):
    """
    BR-STF-002 (Improve). Legacy stored these as varchar(100) holding the lookup
    id as a string — and the form's placeholder was persisted, so several live
    staff rows literally read department='select', designation='select'.
    """
    assert staff.department == department
    assert staff.designation == designation
    assert isinstance(staff.department, Department)
    assert isinstance(staff.designation, Designation)


@pytest.mark.django_db
def test_department_name_is_unique(department):
    with pytest.raises(IntegrityError):
        Department.objects.create(name="INFANT DEPARTMENT")


@pytest.mark.django_db
def test_designation_name_is_unique(designation):
    with pytest.raises(IntegrityError):
        Designation.objects.create(name="Head Teacher")


@pytest.mark.django_db
def test_department_in_use_is_protected(staff, department):
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError):
        department.delete()


@pytest.mark.django_db
def test_staff_may_have_no_department(seeded):
    """Legacy's 'select' rows become an honest NULL rather than a fake value."""
    staff = staff_service.onboard_staff(first_name="E", last_name="Five")
    assert staff.department is None
    assert staff.designation is None


# ------------------------------------------------------------ BR-STF-003/004


@pytest.mark.django_db
def test_onboarding_creates_a_linked_user_account(staff):
    """BR-STF-003: a staff member without a login cannot use the system."""
    assert staff.user is not None
    assert staff.user.user_type == "staff"
    assert staff.user.must_change_password is True
    assert staff.user.password.startswith(("argon2", "pbkdf2", "md5"))


@pytest.mark.django_db
def test_staff_can_hold_several_roles(staff, seeded):
    """
    BR-STF-004 (Improve). Legacy `Staff_model::checkLogin()` did
    `$record->roles = array($roles[0]->name => $roles[0]->role_id)` — only the
    FIRST role was ever loaded, silently dropping the rest.
    """
    staff_service.assign_roles(
        user_account=staff.user, role_codes=["teacher", "hr_officer"]
    )
    codes = set(staff.user.roles.values_list("code", flat=True))
    assert codes == {"teacher", "hr_officer"}

    # And both actually resolve into the permission map.
    permissions = staff.user.get_permission_map()
    assert "examinations.mark" in permissions   # from teacher
    assert "payroll.payslip" in permissions     # from hr_officer


@pytest.mark.django_db
def test_assigning_an_unknown_role_is_refused(staff):
    with pytest.raises(staff_service.StaffError) as exc:
        staff_service.assign_roles(user_account=staff.user, role_codes=["wizard"])
    assert exc.value.code == "unknown_role"


@pytest.mark.django_db
def test_inactive_roles_cannot_be_assigned(staff, seeded):
    role = Role.objects.get(code="librarian")
    role.is_active = False
    role.save(update_fields=["is_active"])

    with pytest.raises(staff_service.StaffError) as exc:
        staff_service.assign_roles(user_account=staff.user, role_codes=["librarian"])
    assert exc.value.code == "unknown_role"


@pytest.mark.django_db
def test_roles_are_replaced_not_appended(staff, seeded):
    staff_service.assign_roles(user_account=staff.user, role_codes=["teacher"])
    staff_service.assign_roles(user_account=staff.user, role_codes=["librarian"])
    assert list(staff.user.roles.values_list("code", flat=True)) == ["librarian"]


@pytest.mark.django_db
def test_duplicate_email_is_refused(seeded, staff):
    with pytest.raises(staff_service.StaffError) as exc:
        staff_service.onboard_staff(
            first_name="F", last_name="Six", email="t.moyo@example.com"
        )
    assert exc.value.code == "email_taken"


@pytest.mark.django_db
def test_duplicate_usernames_are_avoided(seeded):
    a = staff_service.onboard_staff(
        first_name="G", last_name="Seven", username="jdoe"
    )
    b = staff_service.onboard_staff(
        first_name="H", last_name="Eight", username="jdoe"
    )
    assert a.user.username != b.user.username


# ------------------------------------------------------------ BR-STF-005/006


@pytest.mark.django_db
def test_serving_staff_have_no_leaving_date(staff):
    """
    BR-STF-005 (Improve). Legacy `date_of_leaving` was `date NOT NULL`, so every
    serving staff member carried a zero-date ('0000-00-00').
    """
    assert staff.left_on is None


@pytest.mark.django_db
def test_deactivating_staff_disables_their_login_and_records_leaving(staff):
    """
    BR-STF-006 (Improve). Legacy flipped staff.is_active but left the account
    able to sign in.
    """
    staff_service.set_staff_active(staff=staff, is_active=False)
    staff.refresh_from_db()
    staff.user.refresh_from_db()

    assert staff.is_active is False
    assert staff.left_on is not None
    assert staff.user.is_active is False


@pytest.mark.django_db
def test_reactivating_clears_the_leaving_date(staff):
    staff_service.set_staff_active(staff=staff, is_active=False)
    staff_service.set_staff_active(staff=staff, is_active=True)
    staff.refresh_from_db()
    assert staff.is_active is True
    assert staff.left_on is None
    assert staff.user.is_active is True


# ---------------------------------------------------------------- BR-STF-007


@pytest.mark.django_db
def test_staff_documents_are_rows_not_fixed_columns(staff):
    """
    BR-STF-007 (Improve). Legacy had four FIXED slots — resume, joining_letter,
    resignation_letter and ONE other_document pair — so a staff member could
    hold at most one miscellaneous document.
    """
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.staff.models import StaffDocument

    for index in range(3):
        StaffDocument.objects.create(
            staff=staff,
            document_type="other",
            title=f"Certificate {index}",
            file=SimpleUploadedFile(f"c{index}.pdf", b"x"),
        )
    assert staff.documents.filter(document_type="other").count() == 3


# ------------------------------------------------------------------ lifecycle


@pytest.mark.django_db
def test_staff_are_soft_deleted(staff):
    pk = staff.pk
    staff.delete()
    assert not StaffProfile.objects.filter(pk=pk).exists()
    assert StaffProfile.all_objects.filter(pk=pk).exists()


@pytest.mark.django_db
def test_onboarding_is_atomic(seeded, department):
    """A failed onboarding must not leave an orphaned user account."""
    from apps.accounts.models import User

    before = User.objects.count()
    with pytest.raises(staff_service.StaffError):
        with transaction.atomic():
            staff_service.onboard_staff(
                first_name="I", last_name="Nine", role_codes=["not-a-role"]
            )
    assert User.objects.count() == before
