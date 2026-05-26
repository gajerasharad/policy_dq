"""
Unit tests for ``validators/cross_field.py``.

Covers Requirements 11.1 – 11.5:
  11.1  Violation when ``field_a >= field_b`` condition is not satisfied
  11.2  Violation when ``field_a <= field_b`` condition is not satisfied
  11.3  Violation when ``field_a == field_b`` condition is not satisfied
  11.4  Violation when either field is absent from the record
  11.5  No violation when the condition is satisfied
"""

from __future__ import annotations

import pytest

from policy_dq.models import Record, Rule, RuleType, Severity
from policy_dq.validators.cross_field import check_cross_field


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rule(
    field_a: str = "a",
    field_b: str = "b",
    operator: str = ">=",
    severity: Severity = Severity.ERROR,
) -> Rule:
    return Rule(
        name="test_cross_field_rule",
        type=RuleType.CROSS_FIELD,
        field=None,
        severity=severity,
        params={"field_a": field_a, "field_b": field_b, "operator": operator},
    )


def _make_record(a: object, b: object, index: int = 0) -> Record:
    return Record(index=index, fields={"a": a, "b": b})


def _make_record_missing_a(b: object, index: int = 0) -> Record:
    return Record(index=index, fields={"b": b})


def _make_record_missing_b(a: object, index: int = 0) -> Record:
    return Record(index=index, fields={"a": a})


def _make_record_missing_both(index: int = 0) -> Record:
    return Record(index=index, fields={})


# ---------------------------------------------------------------------------
# Requirement 11.4 — violation when either field is absent
# ---------------------------------------------------------------------------


class TestMissingFields:
    def test_field_a_absent_produces_violation(self) -> None:
        record = _make_record_missing_a(b=10)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1
        assert violations[0].field_name == "a"
        assert "a" in violations[0].message

    def test_field_b_absent_produces_violation(self) -> None:
        record = _make_record_missing_b(a=10)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1
        assert violations[0].field_name == "b"
        assert "b" in violations[0].message

    def test_both_fields_absent_produces_violation_for_field_a(self) -> None:
        # field_a is checked first; only one violation is returned
        record = _make_record_missing_both()
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1
        assert violations[0].field_name == "a"

    def test_missing_field_violation_mentions_operator(self) -> None:
        record = _make_record_missing_a(b=5)
        violations = check_cross_field(record, _make_rule(operator="<="))
        assert "<=" in violations[0].message

    def test_missing_field_violation_has_correct_record_index(self) -> None:
        record = Record(index=7, fields={"b": 10})
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert violations[0].record_index == 7

    def test_missing_field_violation_inherits_severity(self) -> None:
        record = _make_record_missing_a(b=5)
        rule = _make_rule(operator=">=", severity=Severity.WARNING)
        violations = check_cross_field(record, rule)
        assert violations[0].severity == Severity.WARNING


# ---------------------------------------------------------------------------
# Requirement 11.1 — >= operator
# ---------------------------------------------------------------------------


class TestGreaterThanOrEqual:
    def test_a_greater_than_b_no_violation(self) -> None:
        record = _make_record(a=10, b=5)
        assert check_cross_field(record, _make_rule(operator=">=")) == []

    def test_a_equal_to_b_no_violation(self) -> None:
        record = _make_record(a=5, b=5)
        assert check_cross_field(record, _make_rule(operator=">=")) == []

    def test_a_less_than_b_produces_violation(self) -> None:
        record = _make_record(a=3, b=5)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1

    def test_float_values_a_less_than_b_produces_violation(self) -> None:
        record = _make_record(a=4.99, b=5.0)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1

    def test_string_numeric_values_a_less_than_b_produces_violation(self) -> None:
        record = _make_record(a="3", b="5")
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1

    def test_string_numeric_values_a_greater_than_b_no_violation(self) -> None:
        record = _make_record(a="10", b="5")
        assert check_cross_field(record, _make_rule(operator=">=")) == []

    def test_non_numeric_a_produces_violation(self) -> None:
        record = _make_record(a="abc", b=5)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1
        assert "a" in violations[0].message
        assert "non-numeric" in violations[0].message

    def test_non_numeric_b_produces_violation(self) -> None:
        record = _make_record(a=10, b="xyz")
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1
        assert "b" in violations[0].message
        assert "non-numeric" in violations[0].message

    def test_violation_message_mentions_both_fields_and_operator(self) -> None:
        record = _make_record(a=1, b=10)
        violations = check_cross_field(record, _make_rule(operator=">="))
        msg = violations[0].message
        assert "a" in msg
        assert "b" in msg
        assert ">=" in msg

    def test_negative_numbers_a_less_than_b_produces_violation(self) -> None:
        record = _make_record(a=-10, b=-5)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1

    def test_negative_numbers_a_greater_than_b_no_violation(self) -> None:
        record = _make_record(a=-5, b=-10)
        assert check_cross_field(record, _make_rule(operator=">=")) == []


# ---------------------------------------------------------------------------
# Requirement 11.2 — <= operator
# ---------------------------------------------------------------------------


class TestLessThanOrEqual:
    def test_a_less_than_b_no_violation(self) -> None:
        record = _make_record(a=3, b=5)
        assert check_cross_field(record, _make_rule(operator="<=")) == []

    def test_a_equal_to_b_no_violation(self) -> None:
        record = _make_record(a=5, b=5)
        assert check_cross_field(record, _make_rule(operator="<=")) == []

    def test_a_greater_than_b_produces_violation(self) -> None:
        record = _make_record(a=10, b=5)
        violations = check_cross_field(record, _make_rule(operator="<="))
        assert len(violations) == 1

    def test_float_values_a_greater_than_b_produces_violation(self) -> None:
        record = _make_record(a=5.01, b=5.0)
        violations = check_cross_field(record, _make_rule(operator="<="))
        assert len(violations) == 1

    def test_string_numeric_values_a_greater_than_b_produces_violation(self) -> None:
        record = _make_record(a="10", b="5")
        violations = check_cross_field(record, _make_rule(operator="<="))
        assert len(violations) == 1

    def test_non_numeric_a_produces_violation(self) -> None:
        record = _make_record(a="not-a-number", b=5)
        violations = check_cross_field(record, _make_rule(operator="<="))
        assert len(violations) == 1
        assert "a" in violations[0].message

    def test_non_numeric_b_produces_violation(self) -> None:
        record = _make_record(a=5, b="not-a-number")
        violations = check_cross_field(record, _make_rule(operator="<="))
        assert len(violations) == 1
        assert "b" in violations[0].message

    def test_violation_message_mentions_both_fields_and_operator(self) -> None:
        record = _make_record(a=10, b=1)
        violations = check_cross_field(record, _make_rule(operator="<="))
        msg = violations[0].message
        assert "a" in msg
        assert "b" in msg
        assert "<=" in msg


# ---------------------------------------------------------------------------
# Requirement 11.3 — == operator
# ---------------------------------------------------------------------------


class TestEquality:
    def test_equal_integers_no_violation(self) -> None:
        record = _make_record(a=5, b=5)
        assert check_cross_field(record, _make_rule(operator="==")) == []

    def test_equal_strings_no_violation(self) -> None:
        record = _make_record(a="hello", b="hello")
        assert check_cross_field(record, _make_rule(operator="==")) == []

    def test_equal_floats_no_violation(self) -> None:
        record = _make_record(a=3.14, b=3.14)
        assert check_cross_field(record, _make_rule(operator="==")) == []

    def test_unequal_integers_produces_violation(self) -> None:
        record = _make_record(a=1, b=2)
        violations = check_cross_field(record, _make_rule(operator="=="))
        assert len(violations) == 1

    def test_unequal_strings_produces_violation(self) -> None:
        record = _make_record(a="foo", b="bar")
        violations = check_cross_field(record, _make_rule(operator="=="))
        assert len(violations) == 1

    def test_none_equal_to_none_no_violation(self) -> None:
        record = _make_record(a=None, b=None)
        assert check_cross_field(record, _make_rule(operator="==")) == []

    def test_none_not_equal_to_value_produces_violation(self) -> None:
        record = _make_record(a=None, b=5)
        violations = check_cross_field(record, _make_rule(operator="=="))
        assert len(violations) == 1

    def test_integer_not_equal_to_string_produces_violation(self) -> None:
        # Python: 1 != "1" → violation
        record = _make_record(a=1, b="1")
        violations = check_cross_field(record, _make_rule(operator="=="))
        assert len(violations) == 1

    def test_violation_message_mentions_both_fields_and_operator(self) -> None:
        record = _make_record(a="x", b="y")
        violations = check_cross_field(record, _make_rule(operator="=="))
        msg = violations[0].message
        assert "a" in msg
        assert "b" in msg
        assert "==" in msg

    def test_equal_zero_values_no_violation(self) -> None:
        record = _make_record(a=0, b=0)
        assert check_cross_field(record, _make_rule(operator="==")) == []


# ---------------------------------------------------------------------------
# Requirement 11.5 — no violation when condition is satisfied
# ---------------------------------------------------------------------------


class TestNoViolationWhenSatisfied:
    @pytest.mark.parametrize(
        "a, b, operator",
        [
            (10, 5, ">="),
            (5, 5, ">="),
            (3, 5, "<="),
            (5, 5, "<="),
            (7, 7, "=="),
            ("same", "same", "=="),
            ("10", "5", ">="),
            ("3", "10", "<="),
        ],
    )
    def test_satisfied_condition_returns_empty_list(
        self, a: object, b: object, operator: str
    ) -> None:
        record = _make_record(a=a, b=b)
        result = check_cross_field(record, _make_rule(operator=operator))
        assert result == [], (
            f"Expected no violation for {a!r} {operator} {b!r}"
        )


# ---------------------------------------------------------------------------
# Violation structure
# ---------------------------------------------------------------------------


class TestViolationStructure:
    def test_violation_rule_name_matches_rule(self) -> None:
        rule = Rule(
            name="my_cross_rule",
            type=RuleType.CROSS_FIELD,
            field=None,
            severity=Severity.ERROR,
            params={"field_a": "a", "field_b": "b", "operator": ">="},
        )
        record = _make_record(a=1, b=10)
        violations = check_cross_field(record, rule)
        assert violations[0].rule_name == "my_cross_rule"

    def test_violation_inherits_severity_from_rule(self) -> None:
        rule = _make_rule(operator=">=", severity=Severity.WARNING)
        record = _make_record(a=1, b=10)
        violations = check_cross_field(record, rule)
        assert violations[0].severity == Severity.WARNING

    def test_violation_record_index_matches(self) -> None:
        record = Record(index=3, fields={"a": 1, "b": 10})
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert violations[0].record_index == 3

    def test_returns_list_type(self) -> None:
        record = _make_record(a=10, b=5)
        result = check_cross_field(record, _make_rule(operator=">="))
        assert isinstance(result, list)

    def test_exactly_one_violation_per_failing_record(self) -> None:
        record = _make_record(a=1, b=10)
        violations = check_cross_field(record, _make_rule(operator=">="))
        assert len(violations) == 1

    def test_custom_field_names_appear_in_violation(self) -> None:
        rule = Rule(
            name="date_check",
            type=RuleType.CROSS_FIELD,
            field=None,
            severity=Severity.ERROR,
            params={"field_a": "start_date_val", "field_b": "end_date_val", "operator": "<="},
        )
        record = Record(index=0, fields={"start_date_val": 100, "end_date_val": 50})
        violations = check_cross_field(record, rule)
        assert len(violations) == 1
        assert "start_date_val" in violations[0].message
        assert "end_date_val" in violations[0].message
