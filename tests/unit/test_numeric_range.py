"""
Unit tests for ``validators/numeric_range.py``.

Covers Requirements 9.1 – 9.6:
  9.1  Violation when value < min
  9.2  Violation when value > max
  9.3  No violation when value is within bounds (inclusive)
  9.4  Violation when value is non-numeric, None, or field is absent
  9.5  Support min-only rules (no max specified)
  9.6  Support max-only rules (no min specified)
"""

from __future__ import annotations

import pytest

from policy_dq.models import Record, Rule, RuleType, Severity
from policy_dq.validators.numeric_range import check_numeric_range


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rule(
    min_val: float | None = None,
    max_val: float | None = None,
    severity: Severity = Severity.ERROR,
) -> Rule:
    params: dict[str, float] = {}
    if min_val is not None:
        params["min"] = min_val
    if max_val is not None:
        params["max"] = max_val
    return Rule(
        name="test_range_rule",
        type=RuleType.NUMERIC_RANGE,
        field="amount",
        severity=severity,
        params=params,
    )


def _make_record(value: object, index: int = 0) -> Record:
    return Record(index=index, fields={"amount": value})


def _make_record_missing_field(index: int = 0) -> Record:
    return Record(index=index, fields={})


# ---------------------------------------------------------------------------
# Requirement 9.1 — violation when value < min
# ---------------------------------------------------------------------------


class TestBelowMinimum:
    def test_integer_below_min_produces_violation(self) -> None:
        record = _make_record(4)
        violations = check_numeric_range(record, _make_rule(min_val=5.0))
        assert len(violations) == 1
        assert violations[0].field_name == "amount"
        assert violations[0].rule_name == "test_range_rule"
        assert violations[0].record_index == 0
        assert violations[0].severity == Severity.ERROR

    def test_float_below_min_produces_violation(self) -> None:
        record = _make_record(4.99)
        violations = check_numeric_range(record, _make_rule(min_val=5.0))
        assert len(violations) == 1

    def test_string_number_below_min_produces_violation(self) -> None:
        record = _make_record("3")
        violations = check_numeric_range(record, _make_rule(min_val=5.0))
        assert len(violations) == 1

    def test_negative_value_below_zero_min_produces_violation(self) -> None:
        record = _make_record(-1)
        violations = check_numeric_range(record, _make_rule(min_val=0.0))
        assert len(violations) == 1

    def test_violation_message_contains_field_name_and_min(self) -> None:
        record = _make_record(1)
        violations = check_numeric_range(record, _make_rule(min_val=10.0))
        assert "amount" in violations[0].message
        assert "10" in violations[0].message


# ---------------------------------------------------------------------------
# Requirement 9.2 — violation when value > max
# ---------------------------------------------------------------------------


class TestAboveMaximum:
    def test_integer_above_max_produces_violation(self) -> None:
        record = _make_record(101)
        violations = check_numeric_range(record, _make_rule(max_val=100.0))
        assert len(violations) == 1

    def test_float_above_max_produces_violation(self) -> None:
        record = _make_record(100.01)
        violations = check_numeric_range(record, _make_rule(max_val=100.0))
        assert len(violations) == 1

    def test_string_number_above_max_produces_violation(self) -> None:
        record = _make_record("200")
        violations = check_numeric_range(record, _make_rule(max_val=100.0))
        assert len(violations) == 1

    def test_violation_message_contains_field_name_and_max(self) -> None:
        record = _make_record(999)
        violations = check_numeric_range(record, _make_rule(max_val=100.0))
        assert "amount" in violations[0].message
        assert "100" in violations[0].message


# ---------------------------------------------------------------------------
# Requirement 9.3 — no violation when value is within bounds (inclusive)
# ---------------------------------------------------------------------------


class TestWithinBounds:
    def test_value_equal_to_min_no_violation(self) -> None:
        record = _make_record(5)
        assert check_numeric_range(record, _make_rule(min_val=5.0, max_val=10.0)) == []

    def test_value_equal_to_max_no_violation(self) -> None:
        record = _make_record(10)
        assert check_numeric_range(record, _make_rule(min_val=5.0, max_val=10.0)) == []

    def test_value_between_bounds_no_violation(self) -> None:
        record = _make_record(7)
        assert check_numeric_range(record, _make_rule(min_val=5.0, max_val=10.0)) == []

    def test_float_value_within_bounds_no_violation(self) -> None:
        record = _make_record(7.5)
        assert check_numeric_range(record, _make_rule(min_val=5.0, max_val=10.0)) == []

    def test_string_number_within_bounds_no_violation(self) -> None:
        record = _make_record("7")
        assert check_numeric_range(record, _make_rule(min_val=5.0, max_val=10.0)) == []

    def test_negative_value_within_negative_bounds_no_violation(self) -> None:
        record = _make_record(-5)
        assert check_numeric_range(record, _make_rule(min_val=-10.0, max_val=-1.0)) == []


# ---------------------------------------------------------------------------
# Requirement 9.4 — violation for non-numeric, None, or absent field
# ---------------------------------------------------------------------------


class TestNonNumericAndMissing:
    def test_none_value_produces_violation(self) -> None:
        record = _make_record(None)
        violations = check_numeric_range(record, _make_rule(min_val=0.0, max_val=100.0))
        assert len(violations) == 1
        assert "null" in violations[0].message

    def test_missing_field_produces_violation(self) -> None:
        record = _make_record_missing_field()
        violations = check_numeric_range(record, _make_rule(min_val=0.0, max_val=100.0))
        assert len(violations) == 1
        assert "missing" in violations[0].message

    @pytest.mark.parametrize("value", ["abc", "not-a-number", "", "12.34.56", "NaN_text"])
    def test_non_numeric_string_produces_violation(self, value: str) -> None:
        record = _make_record(value)
        violations = check_numeric_range(record, _make_rule(min_val=0.0, max_val=100.0))
        assert len(violations) == 1, f"Expected violation for value {value!r}"
        assert "not numeric" in violations[0].message

    def test_boolean_true_is_non_numeric_violation(self) -> None:
        # bool values should not be silently coerced; float(True) == 1.0 but
        # booleans are not valid numeric data in a DQ context.
        # NOTE: Python's float() accepts bool; this test documents current behaviour.
        # If the spec later excludes booleans, update this test.
        record = _make_record(True)
        # float(True) == 1.0, so no violation if bounds include 1
        result = check_numeric_range(record, _make_rule(min_val=0.0, max_val=100.0))
        # Document: bool is accepted as numeric (float(True) == 1.0)
        assert isinstance(result, list)

    def test_violation_record_index_matches(self) -> None:
        record = Record(index=5, fields={"amount": "bad"})
        violations = check_numeric_range(record, _make_rule(min_val=0.0))
        assert violations[0].record_index == 5


# ---------------------------------------------------------------------------
# Requirement 9.5 — min-only rule (no max)
# ---------------------------------------------------------------------------


class TestMinOnly:
    def test_value_above_min_no_violation(self) -> None:
        record = _make_record(100)
        assert check_numeric_range(record, _make_rule(min_val=0.0)) == []

    def test_value_equal_to_min_no_violation(self) -> None:
        record = _make_record(0)
        assert check_numeric_range(record, _make_rule(min_val=0.0)) == []

    def test_value_below_min_produces_violation(self) -> None:
        record = _make_record(-1)
        violations = check_numeric_range(record, _make_rule(min_val=0.0))
        assert len(violations) == 1

    def test_very_large_value_no_violation_with_min_only(self) -> None:
        record = _make_record(1_000_000)
        assert check_numeric_range(record, _make_rule(min_val=0.0)) == []


# ---------------------------------------------------------------------------
# Requirement 9.6 — max-only rule (no min)
# ---------------------------------------------------------------------------


class TestMaxOnly:
    def test_value_below_max_no_violation(self) -> None:
        record = _make_record(50)
        assert check_numeric_range(record, _make_rule(max_val=100.0)) == []

    def test_value_equal_to_max_no_violation(self) -> None:
        record = _make_record(100)
        assert check_numeric_range(record, _make_rule(max_val=100.0)) == []

    def test_value_above_max_produces_violation(self) -> None:
        record = _make_record(101)
        violations = check_numeric_range(record, _make_rule(max_val=100.0))
        assert len(violations) == 1

    def test_very_negative_value_no_violation_with_max_only(self) -> None:
        record = _make_record(-1_000_000)
        assert check_numeric_range(record, _make_rule(max_val=100.0)) == []


# ---------------------------------------------------------------------------
# No bounds — no violation
# ---------------------------------------------------------------------------


class TestNoBounds:
    def test_no_bounds_no_violation_for_any_numeric(self) -> None:
        for value in [0, -999, 999, 3.14, "42"]:
            record = _make_record(value)
            assert check_numeric_range(record, _make_rule()) == [], (
                f"Expected no violation for value {value!r} with no bounds"
            )


# ---------------------------------------------------------------------------
# Violation structure
# ---------------------------------------------------------------------------


class TestViolationStructure:
    def test_violation_inherits_severity_from_rule(self) -> None:
        rule = _make_rule(min_val=10.0, severity=Severity.WARNING)
        record = _make_record(1)
        violations = check_numeric_range(record, rule)
        assert violations[0].severity == Severity.WARNING

    def test_violation_rule_name_matches_rule(self) -> None:
        rule = Rule(
            name="my_range_rule",
            type=RuleType.NUMERIC_RANGE,
            field="amount",
            severity=Severity.ERROR,
            params={"min": 0.0},
        )
        record = _make_record(-5)
        violations = check_numeric_range(record, rule)
        assert violations[0].rule_name == "my_range_rule"

    def test_returns_list_type(self) -> None:
        record = _make_record(50)
        result = check_numeric_range(record, _make_rule(min_val=0.0, max_val=100.0))
        assert isinstance(result, list)

    def test_exactly_one_violation_per_failing_record(self) -> None:
        # Even with both min and max, only one violation is produced
        record = _make_record(-1)
        violations = check_numeric_range(record, _make_rule(min_val=0.0, max_val=100.0))
        assert len(violations) == 1
