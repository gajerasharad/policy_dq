"""
Validator for the ``numeric_range`` rule type.

A numeric-range rule checks that a specified field's value falls within a
configured numeric interval.

Violation conditions:
  - Field is absent from the record (Requirement 9.4).
  - Field value is ``None`` (Requirement 9.4).
  - Field value is non-numeric (cannot be parsed as float) (Requirement 9.4).
  - Field value is less than ``min`` (Requirement 9.1).
  - Field value is greater than ``max`` (Requirement 9.2).

No violation is produced when the value is within bounds, inclusive
(Requirement 9.3).

The ``rule.params`` dict may contain:
  - ``{"min": <number>}``  — lower bound only (Requirement 9.5)
  - ``{"max": <number>}``  — upper bound only (Requirement 9.6)
  - ``{"min": <number>, "max": <number>}``  — both bounds
  - ``{}``  — no bounds; no violation is produced

Bounds are inclusive: ``value == min`` and ``value == max`` are both valid.

The field value may be a Python number (from JSON) or a string (from CSV);
both are handled by attempting ``float()`` conversion.
"""

from __future__ import annotations

from policy_dq.models import Record, Rule, Violation


def check_numeric_range(record: Record, rule: Rule) -> list[Violation]:
    """Apply a numeric-range rule to a single record.

    Args:
        record: The record to validate.
        rule:   A ``Rule`` with ``type == RuleType.NUMERIC_RANGE``.
                ``rule.field`` must be set to the target field name.
                ``rule.params`` may contain ``"min"`` and/or ``"max"`` keys.

    Returns:
        A list containing one :class:`~policy_dq.models.Violation` if the
        field is absent, null, non-numeric, below ``min``, or above ``max``;
        or an empty list when the value is within bounds (Requirement 9.3).
    """
    field_name: str = rule.field  # type: ignore[assignment]
    min_bound: float | None = rule.params.get("min")
    max_bound: float | None = rule.params.get("max")

    # Requirement 9.4 — field absent from record
    if not record.has_field(field_name):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' is required for numeric range check "
                    f"but missing from the record."
                ),
            )
        ]

    raw_value = record.get(field_name)

    # Requirement 9.4 — field present but value is None
    if raw_value is None:
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' is required for numeric range check "
                    f"but its value is null."
                ),
            )
        ]

    # Requirement 9.4 — attempt to parse value as float (handles str and numeric types)
    try:
        numeric_value: float = float(raw_value)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' has value {raw_value!r} which is not numeric."
                ),
            )
        ]

    # No bounds configured — no violation
    if min_bound is None and max_bound is None:
        return []

    # Requirement 9.1 — value below minimum (inclusive lower bound)
    if min_bound is not None and numeric_value < float(min_bound):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' has value {raw_value!r} which is below "
                    f"the minimum allowed value of {min_bound}."
                ),
            )
        ]

    # Requirement 9.2 — value above maximum (inclusive upper bound)
    if max_bound is not None and numeric_value > float(max_bound):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' has value {raw_value!r} which is above "
                    f"the maximum allowed value of {max_bound}."
                ),
            )
        ]

    # Requirement 9.3 — value within bounds: no violation
    return []
