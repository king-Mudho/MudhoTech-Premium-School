"""
Root pytest configuration.

Seeding the permission catalogue is the single most expensive thing the test
suite does: `seed_foundation` creates 25 permission groups, ~96 modules and
several hundred role-permission rows. Nearly every module's `seeded` fixture
called it **per test**, so the cost multiplied by the whole suite and the run
time grew linearly with each new module.

Seeding once in `django_db_setup` puts the catalogue in the test database before
any test runs. Every test still executes inside a transaction that is rolled back
afterwards, so tests remain fully isolated — they simply roll back *to* a seeded
baseline instead of an empty one.

Tests that deliberately mutate seeded data (deactivating a role, say) are
unaffected: their changes roll back like any other.
"""

import pytest


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):  # noqa: F811
    """Create the test database, then seed the permission catalogue once."""
    from django.core.management import call_command

    from django.db import connections

    with django_db_blocker.unblock():
        call_command("seed_foundation", verbosity=0)
        # Release the seeding connection. Left open it becomes an idle session on
        # the test database, and PostgreSQL refuses to DROP a database that still
        # has sessions attached — teardown then fails and the *next* run aborts
        # with "database already exists". Django reopens lazily for the tests.
        connections.close_all()


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    """
    Throttle counters live in the cache, not the database, so the per-test
    transaction rollback does not clear them and they leak from one test into
    the next. That makes login and validation tests fail with 429 depending on
    what ran before them — and it got worse once the suite sped up, because more
    requests now land inside the same throttle window.
    """
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def seeded(db):
    """
    Back-compatible marker fixture.

    The catalogue is already seeded for the session (see `django_db_setup`), so
    this only needs to guarantee database access. Kept so existing tests read
    the same way and the intent stays visible at the point of use.
    """
    return None


@pytest.fixture(autouse=True)
def _isolated_media_root(tmp_path, settings):
    """
    Uploads go to a per-test directory, not the development media root.

    The database rolls back between tests, but files written by a `FileField`
    do not: they accumulated in `backend/media/` on every run, orphaned from the
    rows that referenced them. That is only untidy for staff documents; the
    Download Center writes one on almost every test, and a test asserting on
    what is in the centre should not be able to see another test's file.
    """
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.PRIVATE_ADMISSION_ROOT = tmp_path / "private_admission_documents"
    settings.PRIVATE_HOMEWORK_ROOT = tmp_path / "private_homework_submissions"
    settings.ADMISSION_DOCUMENT_RULES = "[]"
