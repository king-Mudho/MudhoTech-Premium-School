"""
Data parity: what the legacy screens said, against what the rebuilt system says.

Not to be confused with the 28 `apps/*/tests/test_parity.py` suites. Those are
**capability** parity — the rebuilt module can do what the legacy module did.
This is **data** parity: given the school's actual rows, do the two systems put
the same number in front of the bursar?

The answer is often no, and that is the point. Legacy's arithmetic is wrong in
several documented, specific ways, so "match legacy exactly" would be a
requirement to reproduce its bugs. What parity means here is narrower and much
more useful:

> **Every difference is either zero or named.**

A difference that is named — with the legacy line of code that causes it and the
business rule that replaces it — is a decision the school signed off. A
difference that is not named is a migration defect. The target is
`unexplained == 0`, and nothing else.
"""
