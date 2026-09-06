"""
Cross-module integration tests.

Not a Django app — it holds no models, no views and is not in `INSTALLED_APPS`.
It lives under `apps/` only because `pytest.ini` sets `testpaths = apps`, and
because these tests belong beside the modules they exercise rather than in a
directory nobody opens.

Every module has its own suite and each passes. That is not the same as the
system working: 29 modules that each hold their own invariants can still
disagree at the seams, and the seams are where a school's money and a learner's
marks actually live. These tests only assert things **no single module's suite
can** — a flow that starts in one module and ends in another.
"""
