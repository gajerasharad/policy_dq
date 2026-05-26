"""
Validator for the ``cross_field`` rule type.

A cross-field rule checks a relational condition between two fields in the
same record.

Violation conditions:
  - ``field_a`` is absent from the record (Requirement 11.4).
  - ``field_b`` is absent from the record (Requirement 11.4).
  - Operator is ``>=`` or ``<=`` and either value is non-numeric (Requirement 11.1, 11.2).
  - The condition ``field_a <operator> field_b`` is not satisfied (Requirements 11.1, 11.2, 11.3).

No violation is produced when the condition is satisfied (Requirement 11.5).

The ``rule.params`` dict must contain:
  - ``"field_a"``: name of the first field
  - ``"field_b"``: name of the second field
  - ``"operator"``: one of ``">="`` , ``"<="`` , ``"=="``

For ``>=`` and ``<=``: both values are parsed as ``float``; non-numeric values
produce a violation.
For ``==``: values are compared using Python's ``==`` operator, which handles
both numeric and string equality naturally.
"""

from __future__ import annotations

from policy_dq.models import Record, Rule, Violation

#: Supported cross-field comparison operators.
_SUPPORTED_OPERATORS: frozenset[str] = frozenset({">=", "<=", "=="})


def check_cross_field(record: Record, rule: Rule) -> list[Violation]:
    """Apply a cross-field rule to a single record.

    Args:
        record: The record to validate.
        rule:   A ``Rule`` with ``type == RuleType.CROSS_FIELD``.
                ``rule.params`` must contain ``"field_a"``, ``"field_b"``,
                and ``"operator"``.

    Returns:
        A list containing one :class:`~policy_dq.models.Violation` if either
        field is absent, either value is non-numeric (for ``>=``/``<=``), or
        the condition is not satisfied; or an empty list when the condition
        holds (Requirement 11.5).
    """
    field_a: str = rule.params["field_a"]
    field_b: str = rule.params["field_b"]
    operator: str = rule.params["operator"]

    # Requirement 11.4 — field_a absent from record
    if not record.has_field(field_a):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_a,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Cross-field check '{field_a} {operator} {field_b}' failed: "
                    f"field '{field_a}' is missing from the record."
                ),
            )
        ]

    # Requirement 11.4 — field_b absent from record
    if not record.has_field(field_b):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_b,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Cross-field check '{field_a} {operator} {field_b}' failed: "
                    f"field '{field_b}' is missing from the record."
                ),
            )
        ]

    value_a = record.get(field_a)
    value_b = record.get(field_b)

    if operator in (">=", "<="):
        return _check_numeric(record, rule, field_a, field_b, operator, value_a, value_b)

    if operator == "==":
        return _check_equality(record, rule, field_a, field_b, value_a, value_b)

    # Unknown operator — produce a violation describing the configuration error
    return [
        Violation(
            rule_name=rule.name,
            field_name=field_a,
            record_index=record.index,
            severity=rule.severity,
            message=(
                f"Cross-field check '{field_a} {operator} {field_b}' failed: "
                f"unsupported operator '{operator}'."
            ),
        )
    ]


def _check_numeric(
    record: Record,
    rule: Rule,
    field_a: str,
    field_b: str,
    operator: str,
    value_a: object,
    value_b: object,
) -> list[Violation]:
    """Perform a numeric comparison (``>=`` or ``<=``) between two field values.

    Both values must be parseable as ``float``; if either is not, a violation
    is returned.

    Args:
        record:   The record being validated.
        rule:     The rule being applied.
        field_a:  Name of the first field.
        field_b:  Name of the second field.
        operator: ``">="`` or ``"<="``
        value_a:  Raw value of ``field_a``.
        value_b:  Raw value of ``field_b``.

    Returns:
        A list with one :class:`~policy_dq.models.Violation`, or an empty list.
    """
    try:
        num_a: float = float(value_a)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_a,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Cross-field check '{field_a} {operator} {field_b}' failed: "
                    f"field '{field_a}' has non-numeric value {value_a!r}."
                ),
            )
        ]

    try:
        num_b: float = float(value_b)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_b,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Cross-field check '{field_a} {operator} {field_b}' failed: "
                    f"field '{field_b}' has non-numeric value {value_b!r}."
                ),
            )
        ]

    # Requirements 11.1 / 11.2 — evaluate the condition
    condition_holds: bool = (num_a >= num_b) if operator == ">=" else (num_a <= num_b)

    if not condition_holds:
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_a,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Cross-field check '{field_a} {operator} {field_b}' failed: "
                    f"{value_a!r} {operator} {value_b!r} is not satisfied."
                ),
            )
        ]

    # Requirement 11.5 — condition satisfied: no violation
    return []


def _check_equality(
    record: Record,
    rule: Rule,
    field_a: str,
    field_b: str,
    value_a: object,
    value_b: object,
) -> list[Violation]:
    """Perform an equality comparison (``==``) between two field values.

    Uses Python's ``==`` operator, which handles both numeric and string
    equality naturally.

    Args:
        record:  The record being validated.
        rule:    The rule being applied.
        field_a: Name of the first field.
        field_b: Name of the second field.
        value_a: Raw value of ``field_a``.
        value_b: Raw value of ``field_b``.

    Returns:
        A list with one :class:`~policy_dq.models.Violation`, or an empty list.
    """
    # Requirement 11.3 — equality check using Python's native == operator
    if value_a != value_b:
        return [
            Violation(
                rule_name=rule.name,
                field_name=field_a,
                record_index=record.index,
                severity=rule.severity,
                message=(
                    f"Cross-field check '{field_a} == {field_b}' failed: "
                    f"{value_a!r} == {value_b!r} is not satisfied."
                ),
            )
        ]

    # Requirement 11.5 — condition satisfied: no violation
    return []
