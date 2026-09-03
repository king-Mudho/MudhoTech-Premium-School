"""
The loaders, imported for their registration side effect.

Order in this list is irrelevant — `registry.resolve_order` computes the real
order from each loader's declared dependencies. It is alphabetical so a new
loader has an obvious place to go.
"""

from . import access, billing, enrolment, examinations, finalise, people, reference

__all__ = [
    "access",
    "billing",
    "enrolment",
    "examinations",
    "finalise",
    "people",
    "reference",
]
