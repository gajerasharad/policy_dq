"""
Validation engine — orchestrates rule dispatch across a dataset.

This module is the single entry point for running a full validation pass.
It dispatches each rule to the appropriate validator module based on
``rule.type``, collects all violations, and assembles a
:class:`~policy_dq.models.ValidationResult`.

Dispatch table
--------------
- ``RuleType.REQUIRED_FIELD``  → :func:`~policy_dq.validators.required_field.check_required_field`  (per record)
- ``RuleType.TYPE_CHECK``      → :func:`~policy_dq.validators.type_check.check_type`                (per record)
- ``RuleType.REGEX``           → :func:`~policy_dq.validators.regex_rule.check_regex`               (per record)
- ``RuleType.NUMERIC_RANGE``   → :func:`~policy_dq.validators.numeric_range.check_numeric_range`    (per record)
- ``RuleType.CROSS_FIELD``     → :func:`~policy_dq.validators.cross_field.check_cross_field`        (per record)
- ``RuleType.UNIQUENESS``      → :func:`~policy_dq.validators.uniqueness.check_uniqueness`          (once per dataset)

Requirements: 12.3, 13.1, 13.2, 13.3, 13.4, 13.5
"""

from __future__ import annotations

from datetime import datetime, timezone

from policy_dq.models import (
    Dataset,
    Rule,
    RuleType,
    Severity,
    SEVERITY_ORDER,
    ValidationResult,
    Violation,
)
from policy_dq.validators.cross_field import check_cross_field
from policy_dq.validators.numeric_range import check_numeric_range
from policy_dq.validators.regex_rule import check_regex
from policy_dq.validators.required_field import check_required_field
from policy_dq.validators.type_check import check_type
from policy_dq.validators.uniqueness import check_uniqueness


def validate(
    dataset: Dataset,
    rules: list[Rule],
    severity_threshold: Severity = Severity.ERROR,
    rule_source: str = "",
) -> ValidationResult:
    """Validate *dataset* against *rules* and return a :class:`~policy_dq.models.ValidationResult`.

    Record-level rules are applied to every record in the dataset.
    Dataset-level rules (``UNIQUENESS``) are applied once across all records.

    Args:
        dataset:            The parsed dataset to validate.
        rules:              Ordered list of rules to apply.
        severity_threshold: Minimum severity that causes ``passed`` to be
                            ``False``.  Defaults to :attr:`~policy_dq.models.Severity.ERROR`.
        rule_source:        Path or URI of the rule source (stored in the
                            result for reporting purposes).

    Returns:
        A :class:`~policy_dq.models.ValidationResult` containing all
        violations and a ``passed`` flag computed from *severity_threshold*.

    Requirements: 12.3, 13.1, 13.2, 13.3, 13.4, 13.5
    """
    violations: list[Violation] = []

    for rule in rules:
        if rule.type == RuleType.UNIQUENESS:
            # Requirement 13.5 — dataset-level rule: applied once, not per record
            violations.extend(check_uniqueness(dataset, rule))
        else:
            # Requirements 13.1–13.4 — record-level rules: applied to every record
            for record in dataset.records:
                if rule.type == RuleType.REQUIRED_FIELD:
                    violations.extend(check_required_field(record, rule))
                elif rule.type == RuleType.TYPE_CHECK:
                    violations.extend(check_type(record, rule))
                elif rule.type == RuleType.REGEX:
                    violations.extend(check_regex(record, rule))
                elif rule.type == RuleType.NUMERIC_RANGE:
                    violations.extend(check_numeric_range(record, rule))
                elif rule.type == RuleType.CROSS_FIELD:
                    violations.extend(check_cross_field(record, rule))
                # Unknown rule types are silently skipped; schema validation
                # should have rejected them before reaching the engine.

    # Requirement 12.3 — passed is True iff no violation meets or exceeds the threshold
    threshold_order: int = SEVERITY_ORDER[severity_threshold]
    passed: bool = not any(
        SEVERITY_ORDER[v.severity] >= threshold_order for v in violations
    )

    timestamp: str = datetime.now(tz=timezone.utc).isoformat()

    return ValidationResult(
        input_file=dataset.source_file,
        rule_source=rule_source,
        timestamp=timestamp,
        record_count=len(dataset.records),
        violations=tuple(violations),
        severity_threshold=severity_threshold,
        passed=passed,
    )
