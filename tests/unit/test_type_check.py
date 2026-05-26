"""
Unit tests for ``validators/type_check.py``.

Covers Requirements 7.1 – 7.6:
  7.1  string  — violation only when value is None/missing
  7.2  integer — whole numbers only; floats and booleans are not integers
  7.3  float   — integers and decimal strings are valid floats
  7.4  boolean — true/false/1/0 (case-insensitive) and Python bool
  7.5  date    — ISO 8601 YYYY-MM-DD; invalid calendar dates are violations
  7.6  no violation when value matches expected type
"""

from __future__ import annotations

import pytest

from policy_dq.models import Record, Rule, RuleType, Severity, Violation
from policy_dq.validators.type_check import check_type


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rule(expected_type: str, severity: Severity = Severity.ERROR) -> Rule:
    return Rule(
        name="test_type_rule",
        type=RuleType.TYPE_CHECK,
        field="value",
        severity=severity,
        params={"expected_type": expected_type},
    )


def _make_record(value: object, index: int = 0) -> Record:
    return Record(index=index, fields={"value": value})


def _make_record_missing_field(index: int = 0) -> Record:
    """Record that does not contain the 'value' field at all."""
    return Record(index=index, fields={})


# ---------------------------------------------------------------------------
# Requirement 7.1 — string
# ---------------------------------------------------------------------------


class TestStringType:
    def test_non_empty_string_no_violation(self) -> None:
        record = _make_record("hello")
        assert check_type(record, _make_rule("string")) == []

    def test_empty_string_no_violation(self) -> None:
        # An empty string is still a string
        record = _make_record("")
        assert check_type(record, _make_rule("string")) == []

    def test_integer_value_no_violation(self) -> None:
        # Any non-None value is a valid string
        record = _make_record(42)
        assert check_type(record, _make_rule("string")) == []

    def test_zero_no_violation(self) -> None:
        record = _make_record(0)
        assert check_type(record, _make_rule("string")) == []

    def test_none_produces_violation(self) -> None:
        record = _make_record(None)
        violations = check_type(record, _make_rule("string"))
        assert len(violations) == 1
        assert violations[0].field_name == "value"
        assert violations[0].rule_name == "test_type_rule"
        assert violations[0].record_index == 0
        assert violations[0].severity == Severity.ERROR

    def test_missing_field_produces_violation(self) -> None:
        record = _make_record_missing_field()
        violations = check_type(record, _make_rule("string"))
        assert len(violations) == 1


# ---------------------------------------------------------------------------
# Requirement 7.2 — integer
# ---------------------------------------------------------------------------


class TestIntegerType:
    @pytest.mark.parametrize("value", [42, -5, 0, "42", "-5", "0", "100"])
    def test_valid_integer_no_violation(self, value: object) -> None:
        record = _make_record(value)
        assert check_type(record, _make_rule("integer")) == []

    @pytest.mark.parametrize(
        "value",
        [
            "3.14",   # float string
            3.14,     # float
            3.0,      # float even if whole number
            "abc",    # non-numeric string
            True,     # bool is not an integer in DQ sense
            False,
            None,
            "",
        ],
    )
    def test_invalid_integer_produces_violation(self, value: object) -> None:
        record = _make_record(value)
        violations = check_type(record, _make_rule("integer"))
        assert len(violations) == 1, f"Expected violation for value {value!r}"

    def test_violation_message_contains_field_name(self) -> None:
        record = _make_record("3.14")
        violations = check_type(record, _make_rule("integer"))
        assert "value" in violations[0].message
        assert "integer" in violations[0].message


# ---------------------------------------------------------------------------
# Requirement 7.3 — float
# ---------------------------------------------------------------------------


class TestFloatType:
    @pytest.mark.parametrize(
        "value",
        [3.14, -2.5, 0.0, 42, -5, "3.14", "-2.5", "42", "0", "1e3"],
    )
    def test_valid_float_no_violation(self, value: object) -> None:
        record = _make_record(value)
        assert check_type(record, _make_rule("float")) == []

    @pytest.mark.parametrize(
        "value",
        [
            "abc",
            "3.14.15",  # malformed
            True,       # bool excluded
            False,
            None,
            "",
        ],
    )
    def test_invalid_float_produces_violation(self, value: object) -> None:
        record = _make_record(value)
        violations = check_type(record, _make_rule("float"))
        assert len(violations) == 1, f"Expected violation for value {value!r}"


# ---------------------------------------------------------------------------
# Requirement 7.4 — boolean
# ---------------------------------------------------------------------------


class TestBooleanType:
    @pytest.mark.parametrize(
        "value",
        [
            True, False,
            "true", "false",
            "True", "False", "TRUE", "FALSE",
            "1", "0",
        ],
    )
    def test_valid_boolean_no_violation(self, value: object) -> None:
        record = _make_record(value)
        assert check_type(record, _make_rule("boolean")) == []

    @pytest.mark.parametrize(
        "value",
        [
            "yes", "no", "on", "off",
            1, 0,       # plain ints (not bool) are not accepted
            "2",
            None,
            "",
            "tRuE1",
        ],
    )
    def test_invalid_boolean_produces_violation(self, value: object) -> None:
        record = _make_record(value)
        violations = check_type(record, _make_rule("boolean"))
        assert len(violations) == 1, f"Expected violation for value {value!r}"


# ---------------------------------------------------------------------------
# Requirement 7.5 — date (ISO 8601 YYYY-MM-DD)
# ---------------------------------------------------------------------------


class TestDateType:
    @pytest.mark.parametrize(
        "value",
        [
            "2024-01-15",
            "2000-02-29",  # 2000 is a leap year
            "1999-12-31",
            "2024-03-01",
        ],
    )
    def test_valid_date_no_violation(self, value: str) -> None:
        record = _make_record(value)
        assert check_type(record, _make_rule("date")) == []

    @pytest.mark.parametrize(
        "value",
        [
            "2024-13-01",   # month 13 doesn't exist
            "2024-00-01",   # month 0 doesn't exist
            "2024-01-32",   # day 32 doesn't exist
            "2023-02-29",   # 2023 is not a leap year
            "01-15-2024",   # wrong order
            "2024/01/15",   # wrong separator
            "20240115",     # no separators
            "not-a-date",
            "",
            None,
            20240115,       # integer
        ],
    )
    def test_invalid_date_produces_violation(self, value: object) -> None:
        record = _make_record(value)
        violations = check_type(record, _make_rule("date"))
        assert len(violations) == 1, f"Expected violation for value {value!r}"


# ---------------------------------------------------------------------------
# Requirement 7.6 — no violation when value matches expected type
# ---------------------------------------------------------------------------


class TestNoViolationOnMatch:
    """Explicit cross-type checks to confirm no false positives."""

    def test_string_value_for_string_rule(self) -> None:
        assert check_type(_make_record("hello"), _make_rule("string")) == []

    def test_integer_string_for_integer_rule(self) -> None:
        assert check_type(_make_record("99"), _make_rule("integer")) == []

    def test_float_string_for_float_rule(self) -> None:
        assert check_type(_make_record("3.14"), _make_rule("float")) == []

    def test_boolean_string_for_boolean_rule(self) -> None:
        assert check_type(_make_record("true"), _make_rule("boolean")) == []

    def test_date_string_for_date_rule(self) -> None:
        assert check_type(_make_record("2024-06-15"), _make_rule("date")) == []


# ---------------------------------------------------------------------------
# Violation structure
# ---------------------------------------------------------------------------


class TestViolationStructure:
    def test_violation_inherits_severity_from_rule(self) -> None:
        rule = _make_rule("integer", severity=Severity.WARNING)
        record = _make_record("not-an-int")
        violations = check_type(record, rule)
        assert violations[0].severity == Severity.WARNING

    def test_violation_record_index_matches_record(self) -> None:
        record = _make_record(None, index=7)
        violations = check_type(record, _make_rule("string"))
        assert violations[0].record_index == 7

    def test_violation_rule_name_matches_rule(self) -> None:
        rule = Rule(
            name="my_custom_rule",
            type=RuleType.TYPE_CHECK,
            field="value",
            severity=Severity.ERROR,
            params={"expected_type": "integer"},
        )
        record = _make_record("bad")
        violations = check_type(record, rule)
        assert violations[0].rule_name == "my_custom_rule"

    def test_returns_list_type(self) -> None:
        record = _make_record("hello")
        result = check_type(record, _make_rule("string"))
        assert isinstance(result, list)

    def test_exactly_one_violation_per_failing_record(self) -> None:
        record = _make_record("not-an-int")
        violations = check_type(record, _make_rule("integer"))
        assert len(violations) == 1


# ---------------------------------------------------------------------------
# Unknown expected_type
# ---------------------------------------------------------------------------


class TestUnknownType:
    def test_unknown_type_produces_violation(self) -> None:
        record = _make_record("anything")
        violations = check_type(record, _make_rule("uuid"))
        assert len(violations) == 1
        assert "uuid" in violations[0].message
