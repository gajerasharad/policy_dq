"""
Validator for the ``required_field`` rule type.

A required-field rule checks that a specified field is present in a record
and contains a non-empty, non-null value.

Violation conditions (Requirements 6.1, 6.2):
  - Field is absent from the record.
  - Field is present but its value is ``None`` or an empty string ``""``.

No violation is produced when the field is present and non-empty (Requirement 6.3).
"""

from __future__ import annotations

from policy_dq.models import Record, Rule, Violation


def check_required_field(record: Record, rule: Rule) -> list[Violation]:
    """Apply a required-field rule to a single record.

    Args:
        record: The record to validate.
        rule:   A ``Rule`` with ``type == RuleType.REQUIRED_FIELD``.
                ``rule.field`` must be set to the target field name.

    Returns:
        A list containing one :class:`~policy_dq.models.Violation` if the
        field is missing or empty/null, or an empty list when the field is
        present and non-empty.
    """
    field_name: str = rule.field  # type: ignore[assignment]

    # Requirement 6.1 — field absent from record
    if not record.has_field(field_name):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=f"Field '{field_name}' is required but missing from the record.",
            )
        ]

    value = record.get(field_name)

    # Requirement 6.2 — field present but null or empty string
    if value is None or value == "":
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=f"Field '{field_name}' is required but must not be empty or null.",
            )
        ]

    # Requirement 6.3 — field present and non-empty: no violation
    return []
