import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    """
    DRF throttling is cache-backed and the cache outlives a single test, so
    without this the login/password-reset scopes leak between tests and later
    tests get spurious 429s.
    """
    cache.clear()
    yield
    cache.clear()
