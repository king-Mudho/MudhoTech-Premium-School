"""
Removing settings that other records depend on.

BR-SYS-002. Years, terms and currencies are referred to from almost every
module. Most of those references are PROTECT, so deleting one in use raised an
unhandled error (a server error); the academics allocations and class teachers
are CASCADE, so deleting a year that only they used removed the year's whole
teaching timetable without a word. Both are refused here, naming what holds it.
"""

from __future__ import annotations

from django.db import transaction


class SettingInUse(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _users(obj, *, ignore=()):
    """The kinds of record that point at `obj`, by plural name."""
    found = []
    for relation in obj._meta.get_fields(include_hidden=True):
        if not (relation.auto_created and not relation.concrete):
            continue
        if relation.related_model in ignore:
            continue
        if relation.related_model._default_manager.filter(
            **{relation.field.name: obj}
        ).exists():
            found.append(str(relation.related_model._meta.verbose_name_plural))
    return found


def _refuse(code, label, users):
    raise SettingInUse(
        code,
        f"{label} is in use ({', '.join(sorted(set(users)))}) and cannot be removed.",
    )


@transaction.atomic
def delete_academic_year(year):
    from apps.schoolsettings.models import AcademicTerm

    users = _users(year, ignore=(AcademicTerm,))
    for term in year.terms.all():
        users += _users(term)
    if users:
        _refuse("academic_year_in_use", f"The {year.name} academic year", users)
    year.delete()


@transaction.atomic
def delete_academic_term(term):
    users = _users(term)
    if users:
        _refuse("academic_term_in_use", str(term), users)
    term.delete()


@transaction.atomic
def delete_currency(currency):
    users = _users(currency)
    if users:
        _refuse("currency_in_use", currency.code, users)
    currency.delete()


@transaction.atomic
def set_current_year(year, *, user=None):
    """
    BR-SYS-004. Only one year is current, and a current term from another year
    is cleared with it, so the year and term the school bills in always agree.
    """
    from apps.schoolsettings.models import AcademicTerm, AcademicYear

    AcademicYear.objects.filter(is_current=True).exclude(pk=year.pk).update(
        is_current=False
    )
    AcademicTerm.objects.filter(is_current=True).exclude(year=year).update(
        is_current=False
    )
    year.is_current = True
    year.updated_by = user
    year.save(update_fields=["is_current", "updated_by", "updated_at"])
    return year


@transaction.atomic
def set_current_term(term, *, user=None):
    """BR-SYS-004. Making a term current makes its year current too."""
    from apps.schoolsettings.models import AcademicTerm

    if not term.year.is_current:
        set_current_year(term.year, user=user)
    AcademicTerm.objects.filter(is_current=True).exclude(pk=term.pk).update(
        is_current=False
    )
    term.is_current = True
    term.updated_by = user
    term.save(update_fields=["is_current", "updated_by", "updated_at"])
    return term
