"""
Validator for the ``type_check`` rule type.

A type-check rule verifies that a specified field's value can be interpreted
as the expected data type.

Supported types and their acceptance criteria:

- ``string``:  Any non-None value is valid (Requirement 7.1).
- ``integer``: Value must be an int or a string that parses as a whole number,
               e.g. ``"42"``, ``"-5"``; ``"3.14"`` is NOT an integer
               (Requirement 7.2).
- ``float``:   Value must be a float/int or a string that parses as a decimal
               number, e.g. ``"3.14"``, ``"42"`` (Requirement 7.3).
- ``boolean``: Value must be one of ``true``, ``false``, ``1``, ``0``
               (case-insensitive) or a Python ``bool`` (Requirement 7.4).
- ``date``:    Value must match ISO 8601 ``YYYY-MM-DD`` and represent a
               calendar-valid date, e.g. ``"2024-01-15"``; ``"2024-13-01"``
               is a violation (Requirement 7.5).

No violation is produced when the value matches the expected type
(Requirement 7.6).

The ``rule.params`` dict must contain ``{"expected_type": "<type_name>"}``.
"""

from __future__ import annotations

import re
from datetime import date

from policy_dq.models import Record, Rule, Violation

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_BOOLEAN_VALUES: frozenset[str] = frozenset({"true", "false", "1", "0"})

# Strict ISO 8601 date pattern: YYYY-MM-DD
_DATE_PATTERN: re.Pattern[str] = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------------------
# Internal type-check helpers
# ---------------------------------------------------------------------------


def _is_string(value: object) -> bool:
    """Return True for any non-None value (all non-None values are strings)."""
    return value is not None


def _is_integer(value: object) -> bool:
    """Return True if *value* is an int or a string that parses as a whole number."""
    if isinstance(value, bool):
        # bool is a subclass of int in Python, but True/False are not integers
        # in the data-quality sense.
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        # 3.0 is technically a whole number but we treat floats as non-integers
        # to match the spec: "floats like '3.14' are NOT integers".
        return False
    if isinstance(value, str):
        try:
            int(value)
            return True
        except ValueError:
            return False
    return False


def _is_float(value: object) -> bool:
    """Return True if *value* is numeric or a string that parses as a float."""
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    if isinstance(value, str):
        try:
            float(value)
            return True
        except ValueError:
            return False
    return False


def _is_boolean(value: object) -> bool:
    """Return True if *value* is a Python bool or an accepted boolean string."""
    if isinstance(value, bool):
        return True
    if isinstance(value, str):
        return value.lower() in _BOOLEAN_VALUES
    return False


def _is_date(value: object) -> bool:
    """Return True if *value* is a string matching ISO 8601 YYYY-MM-DD and is a valid calendar date."""
    if not isinstance(value, str):
        return False
    if not _DATE_PATTERN.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

_TYPE_CHECKERS: dict[str, object] = {
    "string": _is_string,
    "integer": _is_integer,
    "float": _is_float,
    "boolean": _is_boolean,
    "date": _is_date,
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def check_type(record: Record, rule: Rule) -> list[Violation]:
    """Apply a type-check rule to a single record.

    Args:
        record: The record to validate.
        rule:   A ``Rule`` with ``type == RuleType.TYPE_CHECK``.
                ``rule.field`` must be set to the target field name.
                ``rule.params`` must contain ``{"expected_type": "<type>"}``.

    Returns:
        A list containing one :class:`~policy_dq.models.Violation` if the
        field value cannot be interpreted as the expected type, or an empty
        list when the value is valid (Requirement 7.6).
    """
    field_name: str = rule.field  # type: ignore[assignment]
    expected_type: str = rule.params.get("expected_type", "")

    value = record.get(field_name)

    # Resolve the checker function; unknown types always produce a violation.
    checker = _TYPE_CHECKERS.get(expected_type)

    if checker is None:
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}': unknown expected_type '{expected_type}'."
                ),
            )
        ]

    # Run the type check.
    is_valid: bool = checker(value)  # type: ignore[operator]

    if is_valid:
        return []

    return [
        Violation(
            rule_name=rule.name,
            field_name=field_name,
            record_index=record.index,
            severity=rule.severity,
            message=(
                f"Field '{field_name}' has value {value!r} which cannot be "
                f"interpreted as type '{expected_type}'."
            ),
        )
    ]
