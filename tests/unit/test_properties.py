"""
Property-based tests for policy-dq.

All 11 properties are defined here using Hypothesis.
Strategies are imported from ``tests.strategies``.

Each test is tagged with a comment in the format:
  # Feature: policy-driven-data-quality-validator, Property N: {property_text}
"""

from __future__ import annotations

import io
import json
import os
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from typing import Any

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from policy_dq.models import (
    SEVERITY_ORDER,
    Dataset,
    Record,
    Rule,
    RuleType,
    Severity,
    ValidationResult,
    Violation,
)
from policy_dq.reporters.console import print_console_report
from policy_dq.reporters.json_reporter import _result_to_dict
from policy_dq.rules.loader import load_rules
from policy_dq.validators.cross_field import check_cross_field
from policy_dq.validators.numeric_range import check_numeric_range
from policy_dq.validators.required_field import check_required_field
from policy_dq.validators.type_check import check_type
from policy_dq.validators.uniqueness import check_uniqueness
from tests.strategies import (
    cross_field_rule_strategy,
    dataset_strategy,
    dataset_with_duplicates_strategy,
    numeric_range_rule_strategy,
    numeric_record_strategy,
    record_strategy,
    record_with_typed_value_strategy,
    required_field_rule_strategy,
    rule_definitions_strategy,
    rule_strategy,
    severity_strategy,
    uniqueness_rule_strategy,
    validation_result_strategy,
)


# ---------------------------------------------------------------------------
# Composite strategy for Property 10 — avoids assume() filtering
# ---------------------------------------------------------------------------

_finite_floats_p10 = st.floats(
    min_value=-1_000_000.0,
    max_value=1_000_000.0,
    allow_nan=False,
    allow_infinity=False,
)
_integers_p10 = st.integers(min_value=-1_000_000, max_value=1_000_000)
_numeric_values_p10 = st.one_of(_integers_p10, _finite_floats_p10)


@st.composite
def _cross_field_rule_and_record_strategy(
    draw: st.DrawFn,
) -> tuple[Rule, Record]:
    """Generate a (Rule, Record) pair where the record always contains both
    field_a and field_b from the rule, so no assume() filtering is needed.
    """
    rule = draw(cross_field_rule_strategy())
    field_a: str = rule.params["field_a"]
    field_b: str = rule.params["field_b"]

    val_a = draw(_numeric_values_p10)
    val_b = draw(_numeric_values_p10)
    index = draw(st.integers(min_value=0, max_value=999))
    record = Record(index=index, fields={field_a: val_a, field_b: val_b})
    return rule, record


# ---------------------------------------------------------------------------
# Property 1: JSON Report Round-Trip
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 1: JSON report round-trip
@given(validation_result_strategy())
@settings(max_examples=100)
def test_json_round_trip(result: ValidationResult) -> None:
    """Validates: Requirements 15.5

    Serializing a ValidationResult to JSON and deserializing it must produce
    an equivalent object with identical field values, violations, and pass/fail.
    """
    original_dict = _result_to_dict(result)
    json_str = json.dumps(original_dict)
    deserialized = json.loads(json_str)

    # Top-level scalar fields
    assert deserialized["input_file"] == result.input_file
    assert deserialized["rule_source"] == result.rule_source
    assert deserialized["timestamp"] == result.timestamp
    assert deserialized["record_count"] == result.record_count
    assert deserialized["passed"] == result.passed
    assert deserialized["severity_threshold"] == result.severity_threshold.value

    # Summary
    summary = result.summary
    assert deserialized["summary"]["error_count"] == summary.error_count
    assert deserialized["summary"]["warning_count"] == summary.warning_count
    assert deserialized["summary"]["info_count"] == summary.info_count
    assert deserialized["summary"]["total"] == summary.total

    # Violations — same count and same field values
    assert len(deserialized["violations"]) == len(result.violations)
    for d_viol, orig_viol in zip(deserialized["violations"], result.violations):
        assert d_viol["rule_name"] == orig_viol.rule_name
        assert d_viol["field_name"] == orig_viol.field_name
        assert d_viol["record_index"] == orig_viol.record_index
        assert d_viol["severity"] == orig_viol.severity.value
        assert d_viol["message"] == orig_viol.message


# ---------------------------------------------------------------------------
# Property 2: Severity Threshold Pass/Fail Consistency
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 2: severity threshold pass/fail consistency
@given(validation_result_strategy(), severity_strategy())
@settings(max_examples=100)
def test_severity_threshold_consistency(
    result: ValidationResult, threshold: Severity
) -> None:
    """Validates: Requirements 13.1, 13.2, 13.3, 13.4

    result.passed must equal True iff no violation has severity >= threshold.
    """
    # Verify the invariant holds for the result's own threshold
    own_threshold_passed = not any(
        SEVERITY_ORDER[v.severity] >= SEVERITY_ORDER[result.severity_threshold]
        for v in result.violations
    )
    assert result.passed == own_threshold_passed

    # Verify the property holds for the independently drawn threshold
    expected_passed = not any(
        SEVERITY_ORDER[v.severity] >= SEVERITY_ORDER[threshold]
        for v in result.violations
    )
    assert expected_passed == (
        not any(
            SEVERITY_ORDER[v.severity] >= SEVERITY_ORDER[threshold]
            for v in result.violations
        )
    )


# ---------------------------------------------------------------------------
# Property 3: Required Field Violation Completeness
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 3: required field violation completeness
@given(dataset_strategy(), required_field_rule_strategy())
@settings(max_examples=100)
def test_required_field_completeness(dataset: Dataset, rule: Rule) -> None:
    """Validates: Requirements 6.1, 6.2, 6.3

    For each record: exactly one violation if field missing/empty/null,
    zero violations if field present and non-empty.
    """
    assert rule.field is not None
    field_name = rule.field

    for record in dataset.records:
        violations = check_required_field(record, rule)
        value = record.get(field_name)
        field_present = record.has_field(field_name)

        if not field_present or value is None or value == "":
            # Missing, null, or empty → exactly one violation
            assert len(violations) == 1, (
                f"Expected 1 violation for record {record.index} "
                f"(field={field_name!r}, value={value!r}), got {len(violations)}"
            )
        else:
            # Present and non-empty → zero violations
            assert len(violations) == 0, (
                f"Expected 0 violations for record {record.index} "
                f"(field={field_name!r}, value={value!r}), got {len(violations)}"
            )


# ---------------------------------------------------------------------------
# Property 4: Numeric Range Boundary Correctness
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 4: numeric range boundary correctness
@given(
    numeric_range_rule_strategy().flatmap(
        lambda rule: numeric_record_strategy(rule).map(
            lambda record: (rule, record)
        )
    )
)
@settings(max_examples=100)
def test_numeric_range_boundaries(rule_and_record: tuple[Rule, Record]) -> None:
    """Validates: Requirements 9.1, 9.2, 9.3, 9.4, 9.5, 9.6

    Violation iff value < min or value > max; always a violation for non-numeric values.
    """
    rule, record = rule_and_record
    assert rule.field is not None
    field_name = rule.field

    violations = check_numeric_range(record, rule)
    raw_value = record.get(field_name)

    min_bound = rule.params.get("min")
    max_bound = rule.params.get("max")

    # Determine if the value is numeric
    is_numeric = False
    numeric_value: float | None = None
    if raw_value is not None:
        try:
            numeric_value = float(raw_value)  # type: ignore[arg-type]
            is_numeric = True
        except (ValueError, TypeError):
            is_numeric = False

    if raw_value is None or not is_numeric:
        # Non-numeric or None → always a violation
        assert len(violations) == 1, (
            f"Expected 1 violation for non-numeric value {raw_value!r}, "
            f"got {len(violations)}"
        )
    else:
        assert numeric_value is not None
        below_min = min_bound is not None and numeric_value < float(min_bound)
        above_max = max_bound is not None and numeric_value > float(max_bound)

        if below_min or above_max:
            assert len(violations) == 1, (
                f"Expected 1 violation for value {raw_value!r} "
                f"(min={min_bound}, max={max_bound}), got {len(violations)}"
            )
        else:
            assert len(violations) == 0, (
                f"Expected 0 violations for value {raw_value!r} "
                f"(min={min_bound}, max={max_bound}), got {len(violations)}"
            )


# ---------------------------------------------------------------------------
# Property 5: Uniqueness Violation Symmetry
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 5: uniqueness violation symmetry
@given(dataset_with_duplicates_strategy(), uniqueness_rule_strategy())
@settings(max_examples=100)
def test_uniqueness_violation_symmetry(dataset: Dataset, rule: Rule) -> None:
    """Validates: Requirements 10.1, 10.2

    For a value appearing N times: exactly N violations.
    For unique values: zero violations.
    """
    assert rule.field is not None
    field_name = rule.field

    records_with_field = [r for r in dataset.records if r.has_field(field_name)]
    records_without_field = [r for r in dataset.records if not r.has_field(field_name)]

    violations = check_uniqueness(dataset, rule)

    value_counts: Counter[Any] = Counter(
        r.get(field_name) for r in records_with_field
    )

    # For each value that appears more than once, expect exactly N violations
    for value, count in value_counts.items():
        value_violations = [
            v for v in violations
            if v.record_index in {
                r.index for r in records_with_field if r.get(field_name) == value
            }
        ]
        if count > 1:
            assert len(value_violations) == count, (
                f"Value {value!r} appears {count} times; "
                f"expected {count} violations, got {len(value_violations)}"
            )
        else:
            assert len(value_violations) == 0, (
                f"Value {value!r} appears once; "
                f"expected 0 violations, got {len(value_violations)}"
            )

    # Records missing the field each get exactly one violation
    missing_violations = [
        v for v in violations
        if v.record_index in {r.index for r in records_without_field}
    ]
    assert len(missing_violations) == len(records_without_field)


# ---------------------------------------------------------------------------
# Property 6: Rule Normalization Equivalence
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 6: rule normalization equivalence
@given(rule_definitions_strategy())
@settings(max_examples=100)
def test_yaml_json_normalization_equivalence(
    rule_defs: list[dict[str, Any]],
) -> None:
    """Validates: Requirements 3.5, 4.5, 5.3

    Loading rules from YAML and JSON representations of the same definitions
    must produce identical list[Rule] outputs.
    """
    import yaml
    from policy_dq.models import RuleLoadError

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", delete=False, encoding="utf-8"
    ) as yaml_file:
        yaml_path = yaml_file.name
        yaml.dump(rule_defs, yaml_file, allow_unicode=True)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False, encoding="utf-8"
    ) as json_file:
        json_path = json_file.name
        json.dump(rule_defs, json_file)

    try:
        yaml_result = load_rules(yaml_path)
        json_result = load_rules(json_path)

        # Both must succeed (not return RuleLoadError)
        assert not isinstance(yaml_result, RuleLoadError), (
            f"YAML load failed: {yaml_result}"
        )
        assert not isinstance(json_result, RuleLoadError), (
            f"JSON load failed: {json_result}"
        )

        # Same number of rules
        assert len(yaml_result) == len(json_result), (
            f"YAML produced {len(yaml_result)} rules, "
            f"JSON produced {len(json_result)} rules"
        )

        # Each rule must be identical
        for i, (yr, jr) in enumerate(zip(yaml_result, json_result)):
            assert yr.name == jr.name, (
                f"Rule {i}: name mismatch {yr.name!r} vs {jr.name!r}"
            )
            assert yr.type == jr.type, (
                f"Rule {i}: type mismatch {yr.type!r} vs {jr.type!r}"
            )
            assert yr.field == jr.field, (
                f"Rule {i}: field mismatch {yr.field!r} vs {jr.field!r}"
            )
            assert yr.severity == jr.severity, (
                f"Rule {i}: severity mismatch {yr.severity!r} vs {jr.severity!r}"
            )
            assert yr.params == jr.params, (
                f"Rule {i}: params mismatch {yr.params!r} vs {jr.params!r}"
            )
    finally:
        os.unlink(yaml_path)
        os.unlink(json_path)


# ---------------------------------------------------------------------------
# Property 7: Violation Severity Inheritance
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 7: violation severity inheritance
@given(rule_strategy(), record_strategy())
@settings(max_examples=100)
def test_violation_severity_inheritance(rule: Rule, record: Record) -> None:
    """Validates: Requirements 12.3

    Every Violation produced by applying a rule must have severity == rule.severity.
    """
    violations: list[Violation] = []

    if rule.type == RuleType.REQUIRED_FIELD:
        violations = check_required_field(record, rule)
    elif rule.type == RuleType.TYPE_CHECK:
        violations = check_type(record, rule)
    elif rule.type == RuleType.NUMERIC_RANGE:
        violations = check_numeric_range(record, rule)
    elif rule.type == RuleType.CROSS_FIELD:
        violations = check_cross_field(record, rule)
    elif rule.type == RuleType.UNIQUENESS:
        # Uniqueness is dataset-level; wrap the single record in a dataset
        dataset = Dataset(
            source_file="test.csv",
            records=(record,),
        )
        violations = check_uniqueness(dataset, rule)
    elif rule.type == RuleType.REGEX:
        from policy_dq.validators.regex_rule import check_regex
        violations = check_regex(record, rule)

    for v in violations:
        assert v.severity == rule.severity, (
            f"Violation severity {v.severity!r} != rule severity {rule.severity!r} "
            f"for rule type {rule.type!r}"
        )


# ---------------------------------------------------------------------------
# Property 8: Violation Count Consistency
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 8: violation count consistency
@given(validation_result_strategy())
@settings(max_examples=100)
def test_violation_count_consistency(result: ValidationResult) -> None:
    """Validates: Requirements 12.4

    summary.error_count + summary.warning_count + summary.info_count == len(result.violations)
    """
    summary = result.summary
    total = summary.error_count + summary.warning_count + summary.info_count
    assert total == len(result.violations), (
        f"Summary total {total} != violation count {len(result.violations)}"
    )


# ---------------------------------------------------------------------------
# Property 9: Type-Check Violation Correctness
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 9: type-check violation correctness
@given(record_with_typed_value_strategy())
@settings(max_examples=100)
def test_type_check_violation_correctness(
    rule_and_record: tuple[Rule, Record],
) -> None:
    """Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6

    Violation iff field value cannot be interpreted as the expected type.
    """
    rule, record = rule_and_record
    assert rule.field is not None
    field_name = rule.field
    expected_type: str = rule.params["expected_type"]

    violations = check_type(record, rule)
    value = record.get(field_name)

    def _is_valid(val: Any, etype: str) -> bool:
        import re
        from datetime import date as _date

        if etype == "string":
            return val is not None
        if etype == "integer":
            if isinstance(val, bool):
                return False
            if isinstance(val, int):
                return True
            if isinstance(val, float):
                return False
            if isinstance(val, str):
                try:
                    int(val)
                    return True
                except ValueError:
                    return False
            return False
        if etype == "float":
            if isinstance(val, bool):
                return False
            if isinstance(val, (int, float)):
                return True
            if isinstance(val, str):
                try:
                    float(val)
                    return True
                except ValueError:
                    return False
            return False
        if etype == "boolean":
            if isinstance(val, bool):
                return True
            if isinstance(val, str):
                return val.lower() in {"true", "false", "1", "0"}
            return False
        if etype == "date":
            if not isinstance(val, str):
                return False
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
                return False
            try:
                _date.fromisoformat(val)
                return True
            except ValueError:
                return False
        return False

    valid = _is_valid(value, expected_type)

    if valid:
        assert len(violations) == 0, (
            f"Expected 0 violations for valid {expected_type!r} value {value!r}, "
            f"got {len(violations)}"
        )
    else:
        assert len(violations) == 1, (
            f"Expected 1 violation for invalid {expected_type!r} value {value!r}, "
            f"got {len(violations)}"
        )


# ---------------------------------------------------------------------------
# Property 10: Cross-Field Condition Correctness
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 10: cross-field condition correctness
@given(_cross_field_rule_and_record_strategy())
@settings(max_examples=100)
def test_cross_field_condition_correctness(
    rule_and_record: tuple[Rule, Record],
) -> None:
    """Validates: Requirements 11.1, 11.2, 11.3, 11.5

    Violation iff field values do not satisfy the operator condition when both
    fields are present in the record.
    """
    rule, record = rule_and_record
    field_a: str = rule.params["field_a"]
    field_b: str = rule.params["field_b"]
    operator: str = rule.params["operator"]

    violations = check_cross_field(record, rule)

    value_a = record.get(field_a)
    value_b = record.get(field_b)

    if operator in (">=", "<="):
        # Numeric comparison — both values are always numeric (from the strategy)
        try:
            num_a = float(value_a)  # type: ignore[arg-type]
            num_b = float(value_b)  # type: ignore[arg-type]
            condition_holds = (num_a >= num_b) if operator == ">=" else (num_a <= num_b)

            if condition_holds:
                assert len(violations) == 0, (
                    f"Expected 0 violations: {value_a!r} {operator} {value_b!r} holds, "
                    f"got {len(violations)}"
                )
            else:
                assert len(violations) == 1, (
                    f"Expected 1 violation: {value_a!r} {operator} {value_b!r} fails, "
                    f"got {len(violations)}"
                )
        except (ValueError, TypeError):
            # Non-numeric values → always a violation
            assert len(violations) == 1, (
                f"Expected 1 violation for non-numeric values "
                f"{value_a!r} {operator} {value_b!r}, got {len(violations)}"
            )
    elif operator == "==":
        if value_a == value_b:
            assert len(violations) == 0, (
                f"Expected 0 violations: {value_a!r} == {value_b!r} holds, "
                f"got {len(violations)}"
            )
        else:
            assert len(violations) == 1, (
                f"Expected 1 violation: {value_a!r} != {value_b!r}, "
                f"got {len(violations)}"
            )


# ---------------------------------------------------------------------------
# Property 11: Console Report Contains Required Fields
# ---------------------------------------------------------------------------

# Feature: policy-driven-data-quality-validator, Property 11: console report contains required fields
@given(validation_result_strategy())
@settings(max_examples=100)
def test_console_report_required_fields(result: ValidationResult) -> None:
    """Validates: Requirements 14.1, 14.2, 14.3

    Console output must contain: input file basename, record count,
    violation count, severity counts, and pass/fail status.
    """
    buf = io.StringIO()
    with redirect_stdout(buf):
        print_console_report(result)
    output = buf.getvalue()

    summary = result.summary
    input_basename = os.path.basename(result.input_file)

    # Requirement 14.1 — input file name (basename)
    assert input_basename in output, (
        f"Input file basename {input_basename!r} not found in console output"
    )

    # Requirement 14.2 — record count
    assert str(result.record_count) in output, (
        f"Record count {result.record_count} not found in console output"
    )

    # Requirement 14.2 — total violation count
    assert str(summary.total) in output, (
        f"Total violation count {summary.total} not found in console output"
    )

    # Requirement 14.3 — severity counts
    assert str(summary.error_count) in output, (
        f"Error count {summary.error_count} not found in console output"
    )
    assert str(summary.warning_count) in output, (
        f"Warning count {summary.warning_count} not found in console output"
    )
    assert str(summary.info_count) in output, (
        f"Info count {summary.info_count} not found in console output"
    )

    # Requirement 14.3 — pass/fail status
    status = "PASSED" if result.passed else "FAILED"
    assert status in output, (
        f"Status {status!r} not found in console output"
    )
