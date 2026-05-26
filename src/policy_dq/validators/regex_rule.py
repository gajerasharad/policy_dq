"""
Validator for the ``regex`` rule type.

A regex rule checks that a specified field's value matches a given regular
expression pattern.

Violation conditions (Requirements 8.1, 8.2, 8.3):
  - Field is absent from the record (Requirement 8.3).
  - Field is present but its value is ``None`` (Requirement 8.2).
  - Field value does not fully match the pattern (Requirement 8.1).

No violation is produced when the field is present and its value fully matches
the pattern (Requirement 8.4).

The ``rule.params`` dict must contain ``{"pattern": "<regex_string>"}``.
Invalid regex patterns are caught at load time in ``schema.py``; this
validator assumes the pattern is always valid.
"""

from __future__ import annotations

import re

from policy_dq.models import Record, Rule, Violation


def check_regex(record: Record, rule: Rule) -> list[Violation]:
    """Apply a regex rule to a single record.

    Args:
        record: The record to validate.
        rule:   A ``Rule`` with ``type == RuleType.REGEX``.
                ``rule.field`` must be set to the target field name.
                ``rule.params`` must contain ``{"pattern": "<regex_string>"}``.

    Returns:
        A list containing one :class:`~policy_dq.models.Violation` if the
        field is absent, null, or does not fully match the pattern, or an
        empty list when the value matches (Requirement 8.4).
    """
    field_name: str = rule.field  # type: ignore[assignment]
    pattern: str = rule.params.get("pattern", "")

    # Requirement 8.3 — field absent from record
    if not record.has_field(field_name):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=f"Field '{field_name}' is required for regex check but missing from the record.",
            )
        ]

    value = record.get(field_name)

    # Requirement 8.2 — field present but value is None
    if value is None:
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=f"Field '{field_name}' is required for regex check but its value is null.",
            )
        ]

    # Convert to string (CSV values are always strings, but guard for JSON)
    str_value: str = str(value)

    # Requirement 8.1 — value does not fully match the pattern
    if not re.fullmatch(pattern, str_value):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' has value {str_value!r} which does not "
                    f"match the required pattern '{pattern}'."
                ),
            )
        ]

    # Requirement 8.4 — value matches: no violation
    return []
