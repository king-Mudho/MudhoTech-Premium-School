"""
Serialisation helpers for endpoints that return plain dicts rather than a
Serializer — report payloads, mostly.

Why this exists: DRF's JSON encoder converts `Decimal` to a **float**
(`rest_framework.utils.encoders.JSONEncoder`). Serializer fields avoid that via
`COERCE_DECIMAL_TO_STRING`, but a Decimal sitting in a hand-built dict does not
go through a field — so it silently crosses the wire as a float, which is
exactly what docs/API_CONVENTIONS.md §8 forbids for money and marks.
"""

from decimal import Decimal


def stringify_decimals(value):
    """Recursively replace Decimal with its string form, preserving structure."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: stringify_decimals(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [stringify_decimals(item) for item in value]
    return value
