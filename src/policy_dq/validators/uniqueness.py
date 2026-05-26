"""
Validator for the ``uniqueness`` rule type.

A uniqueness rule checks that all values for a specified field across the
entire dataset are distinct.

This is a **dataset-level** check — it operates on all records at once rather
than a single record.

Violation conditions:
  - A record is missing the target field (Requirement 10.3): one violation per
    such record.
  - A field value appears more than once across the dataset (Requirement 10.1):
    one violation per duplicate occurrence (i.e. every record that holds a
    value already seen).

No violation is produced when all present field values are unique
(Requirement 10.2).
"""

from __future__ import annotations

from collections import Counter

from policy_dq.models import Dataset, Rule, Violation


def check_uniqueness(dataset: Dataset, rule: Rule) -> list[Violation]:
    """Apply a uniqueness rule to an entire dataset.

    Args:
        dataset: The full dataset whose records are to be checked.
        rule:    A ``Rule`` with ``type == RuleType.UNIQUENESS``.
                 ``rule.field`` must be set to the target field name.

    Returns:
        A list of :class:`~policy_dq.models.Violation` objects — one per
        record that is missing the field (Req 10.3) and one per record whose
        field value is a duplicate of a previously seen value (Req 10.1).
        Returns an empty list when all present values are unique (Req 10.2).
    """
    field_name: str = rule.field  # type: ignore[assignment]

    # Separate records into those missing the field and those that have it.
    missing_records = [r for r in dataset.records if not r.has_field(field_name)]
    present_records = [r for r in dataset.records if r.has_field(field_name)]

    violations: list[Violation] = []

    # Requirement 10.3 — one violation per record where the field is absent.
    for record in missing_records:
        violations.append(
            Violation(
                rule_name=rule.name,
                field_name=field_name,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Field '{field_name}' is required for uniqueness check "
                    f"but missing from the record."
                ),
            )
        )

    # Count how many times each value appears across records that have the field.
    value_counts: Counter[object] = Counter(
        record.get(field_name) for record in present_records
    )

    # Requirement 10.1 — one violation per duplicate occurrence.
    # Track how many times we have already emitted a violation for each value
    # so that the *first* occurrence is not flagged (only subsequent ones are).
    seen_counts: Counter[object] = Counter()

    for record in present_records:
        value = record.get(field_name)
        if value_counts[value] > 1:
            seen_counts[value] += 1
            violations.append(
                Violation(
                    rule_name=rule.name,
                    field_name=field_name,
                    record_index=record.index,
                    severity=rule.severity,
                    message=(
                        f"Field '{field_name}' has duplicate value {value!r} "
                        f"(occurrence {seen_counts[value]} of {value_counts[value]})."
                    ),
                )
            )

    # Requirement 10.2 — no violation when all present values are unique.
    return violations
