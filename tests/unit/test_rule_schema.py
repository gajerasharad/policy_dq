"""
Unit tests for ``rules/schema.py`` — validate_and_build_rules.

Covers:
- Missing required fields (name, type, field)
- Unrecognized type value
- Invalid severity value
- Default severity assignment (no severity → error)
- Valid severity values (error, warning, info)
- numeric_range: min > max returns RuleLoadError
- numeric_range: min == max is valid
- numeric_range: min-only and max-only are valid
- regex: invalid pattern returns RuleLoadError
- regex: valid pattern succeeds
- cross_field: field may be None
- Happy path: all rule types accepted
- Multiple rules: first error stops processing
- Params are passed through to Rule.params
"""

from __future__ import annotations

import pytest

from policy_dq.models import Rule, RuleLoadError, RuleType, Severity
from policy_dq.rules.schema import validate_and_build_rules

SOURCE = "test_source.yaml"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rule(**kwargs: object) -> dict:
    """Return a minimal valid required_field rule dict, overriding with kwargs."""
    base: dict = {"name": "test_rule", "type": "required_field", "field": "email"}
    base.update(kwargs)
    return base


# ---------------------------------------------------------------------------
# Missing required fields
# ---------------------------------------------------------------------------


class TestMissingRequiredFields:
    def test_missing_name_returns_error(self) -> None:
        raw = {"type": "required_field", "field": "email"}
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.source == SOURCE
        assert "name" in result.message.lower()
        assert result.rule_name is None

    def test_empty_name_returns_error(self) -> None:
        raw = {"name": "", "type": "required_field", "field": "email"}
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert "name" in result.message.lower()

    def test_missing_type_returns_error(self) -> None:
        raw = {"name": "my_rule", "field": "email"}
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "my_rule"
        assert "type" in result.message.lower()

    def test_missing_field_returns_error(self) -> None:
        raw = {"name": "my_rule", "type": "required_field"}
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "my_rule"
        assert "field" in result.message.lower()

    def test_field_none_for_non_cross_field_returns_error(self) -> None:
        raw = {"name": "my_rule", "type": "regex", "field": None}
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "my_rule"
        assert "field" in result.message.lower()


# ---------------------------------------------------------------------------
# Unrecognized type
# ---------------------------------------------------------------------------


class TestUnrecognizedType:
    def test_unknown_type_returns_error(self) -> None:
        raw = _make_rule(type="unknown_type")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "test_rule"
        assert "unknown_type" in result.message

    def test_empty_type_returns_error(self) -> None:
        raw = _make_rule(type="")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)

    def test_all_valid_types_accepted(self) -> None:
        valid_types = [
            "required_field",
            "type_check",
            "regex",
            "numeric_range",
            "uniqueness",
        ]
        for rule_type in valid_types:
            raw = _make_rule(type=rule_type, name=f"rule_{rule_type}")
            result = validate_and_build_rules([raw], SOURCE)
            assert isinstance(result, list), f"Expected list for type '{rule_type}', got {result}"

    def test_cross_field_type_accepted(self) -> None:
        raw = {
            "name": "cf_rule",
            "type": "cross_field",
            "field_a": "start_date",
            "field_b": "end_date",
            "operator": "<=",
        }
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].type == RuleType.CROSS_FIELD


# ---------------------------------------------------------------------------
# Severity validation
# ---------------------------------------------------------------------------


class TestSeverityValidation:
    def test_invalid_severity_returns_error(self) -> None:
        raw = _make_rule(severity="critical")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "test_rule"
        assert "critical" in result.message

    def test_missing_severity_defaults_to_error(self) -> None:
        raw = _make_rule()
        raw.pop("severity", None)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].severity == Severity.ERROR

    def test_severity_error_accepted(self) -> None:
        raw = _make_rule(severity="error")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].severity == Severity.ERROR

    def test_severity_warning_accepted(self) -> None:
        raw = _make_rule(severity="warning")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].severity == Severity.WARNING

    def test_severity_info_accepted(self) -> None:
        raw = _make_rule(severity="info")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].severity == Severity.INFO


# ---------------------------------------------------------------------------
# numeric_range param validation
# ---------------------------------------------------------------------------


class TestNumericRangeParams:
    def test_min_greater_than_max_returns_error(self) -> None:
        raw = _make_rule(type="numeric_range", min=10, max=5)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "test_rule"
        assert "min" in result.message.lower()
        assert "max" in result.message.lower()

    def test_min_equal_to_max_is_valid(self) -> None:
        raw = _make_rule(type="numeric_range", min=5, max=5)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_min_less_than_max_is_valid(self) -> None:
        raw = _make_rule(type="numeric_range", min=0, max=100)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_min_only_is_valid(self) -> None:
        raw = _make_rule(type="numeric_range", min=0)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_max_only_is_valid(self) -> None:
        raw = _make_rule(type="numeric_range", max=100)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_float_min_greater_than_float_max_returns_error(self) -> None:
        raw = _make_rule(type="numeric_range", min=1.5, max=1.4)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)

    def test_negative_range_valid(self) -> None:
        raw = _make_rule(type="numeric_range", min=-100, max=-1)
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)


# ---------------------------------------------------------------------------
# regex param validation
# ---------------------------------------------------------------------------


class TestRegexParams:
    def test_invalid_regex_pattern_returns_error(self) -> None:
        raw = _make_rule(type="regex", pattern="[invalid(")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "test_rule"
        assert "[invalid(" in result.message

    def test_valid_regex_pattern_accepted(self) -> None:
        raw = _make_rule(type="regex", pattern=r"^\d{3}-\d{4}$")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_empty_pattern_is_valid_regex(self) -> None:
        # An empty string is a valid regex (matches everything)
        raw = _make_rule(type="regex", pattern="")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_complex_valid_pattern_accepted(self) -> None:
        raw = _make_rule(
            type="regex",
            pattern=r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$",
        )
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)

    def test_missing_pattern_does_not_error_at_schema_level(self) -> None:
        # Missing pattern is a validator concern, not a schema concern
        raw = _make_rule(type="regex")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)


# ---------------------------------------------------------------------------
# cross_field: field may be None
# ---------------------------------------------------------------------------


class TestCrossFieldRules:
    def test_cross_field_without_field_key_is_valid(self) -> None:
        raw = {
            "name": "date_order",
            "type": "cross_field",
            "field_a": "start_date",
            "field_b": "end_date",
            "operator": "<=",
        }
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        rule = result[0]
        assert rule.field is None
        assert rule.params["field_a"] == "start_date"
        assert rule.params["field_b"] == "end_date"

    def test_cross_field_with_explicit_field_none_is_valid(self) -> None:
        raw = {
            "name": "date_order",
            "type": "cross_field",
            "field": None,
            "field_a": "start_date",
            "field_b": "end_date",
            "operator": "<=",
        }
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].field is None


# ---------------------------------------------------------------------------
# Happy path — Rule construction
# ---------------------------------------------------------------------------


class TestHappyPath:
    def test_single_valid_rule_returns_list_with_one_rule(self) -> None:
        raw = _make_rule()
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert len(result) == 1
        rule = result[0]
        assert isinstance(rule, Rule)
        assert rule.name == "test_rule"
        assert rule.type == RuleType.REQUIRED_FIELD
        assert rule.field == "email"
        assert rule.severity == Severity.ERROR

    def test_empty_list_returns_empty_list(self) -> None:
        result = validate_and_build_rules([], SOURCE)
        assert result == []

    def test_multiple_valid_rules_all_returned(self) -> None:
        raws = [
            {"name": "rule1", "type": "required_field", "field": "name"},
            {"name": "rule2", "type": "type_check", "field": "age", "expected_type": "integer"},
            {"name": "rule3", "type": "uniqueness", "field": "id"},
        ]
        result = validate_and_build_rules(raws, SOURCE)
        assert isinstance(result, list)
        assert len(result) == 3
        assert result[0].name == "rule1"
        assert result[1].name == "rule2"
        assert result[2].name == "rule3"

    def test_params_passed_through_to_rule(self) -> None:
        raw = _make_rule(type="type_check", expected_type="integer")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        assert result[0].params["expected_type"] == "integer"

    def test_schema_keys_not_in_params(self) -> None:
        raw = _make_rule(severity="warning")
        result = validate_and_build_rules([raw], SOURCE)
        assert isinstance(result, list)
        params = result[0].params
        assert "name" not in params
        assert "type" not in params
        assert "field" not in params
        assert "severity" not in params

    def test_source_preserved_in_error(self) -> None:
        raw = {"type": "required_field", "field": "email"}  # missing name
        result = validate_and_build_rules([raw], "my_rules.yaml")
        assert isinstance(result, RuleLoadError)
        assert result.source == "my_rules.yaml"


# ---------------------------------------------------------------------------
# Multiple rules — first error stops processing
# ---------------------------------------------------------------------------


class TestMultipleRulesErrorHandling:
    def test_first_invalid_rule_stops_processing(self) -> None:
        raws = [
            {"name": "valid_rule", "type": "required_field", "field": "name"},
            {"name": "bad_rule", "type": "unknown_type", "field": "age"},
            {"name": "another_valid", "type": "uniqueness", "field": "id"},
        ]
        result = validate_and_build_rules(raws, SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "bad_rule"

    def test_error_in_second_rule_identified_correctly(self) -> None:
        raws = [
            {"name": "rule1", "type": "required_field", "field": "name"},
            {"name": "rule2", "type": "numeric_range", "field": "age", "min": 100, "max": 0},
        ]
        result = validate_and_build_rules(raws, SOURCE)
        assert isinstance(result, RuleLoadError)
        assert result.rule_name == "rule2"
