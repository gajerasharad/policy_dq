"""Unit tests for validators/required_field.py.

Covers Requirements 6.1, 6.2, and 6.3.
"""

from __future__ import annotations

import pytest

from policy_dq.models import Record, Rule, RuleType, Severity, Violation
from policy_dq.validators.required_field import check_required_field


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rule(field: str, severity: Severity = Severity.ERROR) -> Rule:
    return Rule(name="test_required", type=RuleType.REQUIRED_FIELD, field=field, severity=severity)


def _make_record(index: int, fields: dict) -> Record:
    return Record(index=index, fields=fields)


# ---------------------------------------------------------------------------
# Requirement 6.1 — field missing from record
# ---------------------------------------------------------------------------


class TestFieldMissing:
    def test_missing_field_produces_one_violation(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"name": "Alice"})

        violations = check_required_field(record, rule)

        assert len(violations) == 1

    def test_missing_field_violation_has_correct_rule_name(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {})

        [v] = check_required_field(record, rule)

        assert v.rule_name == "test_required"

    def test_missing_field_violation_has_correct_field_name(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {})

        [v] = check_required_field(record, rule)

        assert v.field_name == "email"

    def test_missing_field_violation_has_correct_record_index(self) -> None:
        rule = _make_rule("email")
        record = _make_record(7, {})

        [v] = check_required_field(record, rule)

        assert v.record_index == 7

    def test_missing_field_violation_inherits_severity(self) -> None:
        rule = _make_rule("email", severity=Severity.WARNING)
        record = _make_record(0, {})

        [v] = check_required_field(record, rule)

        assert v.severity == Severity.WARNING

    def test_missing_field_violation_message_mentions_field(self) -> None:
        rule = _make_rule("customer_id")
        record = _make_record(0, {})

        [v] = check_required_field(record, rule)

        assert "customer_id" in v.message

    def test_empty_record_fields_triggers_violation(self) -> None:
        rule = _make_rule("name")
        record = _make_record(0, {})

        violations = check_required_field(record, rule)

        assert len(violations) == 1


# ---------------------------------------------------------------------------
# Requirement 6.2 — field present but empty string or null
# ---------------------------------------------------------------------------


class TestFieldEmptyOrNull:
    def test_null_value_produces_one_violation(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"email": None})

        violations = check_required_field(record, rule)

        assert len(violations) == 1

    def test_empty_string_produces_one_violation(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"email": ""})

        violations = check_required_field(record, rule)

        assert len(violations) == 1

    def test_null_violation_has_correct_field_name(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"email": None})

        [v] = check_required_field(record, rule)

        assert v.field_name == "email"

    def test_empty_string_violation_has_correct_record_index(self) -> None:
        rule = _make_rule("email")
        record = _make_record(3, {"email": ""})

        [v] = check_required_field(record, rule)

        assert v.record_index == 3

    def test_empty_string_violation_message_mentions_field(self) -> None:
        rule = _make_rule("phone")
        record = _make_record(0, {"phone": ""})

        [v] = check_required_field(record, rule)

        assert "phone" in v.message

    def test_null_violation_inherits_severity(self) -> None:
        rule = _make_rule("email", severity=Severity.INFO)
        record = _make_record(0, {"email": None})

        [v] = check_required_field(record, rule)

        assert v.severity == Severity.INFO


# ---------------------------------------------------------------------------
# Requirement 6.3 — field present and non-empty: no violation
# ---------------------------------------------------------------------------


class TestFieldPresentAndNonEmpty:
    def test_non_empty_string_produces_no_violation(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"email": "alice@example.com"})

        violations = check_required_field(record, rule)

        assert violations == []

    def test_integer_value_produces_no_violation(self) -> None:
        rule = _make_rule("age")
        record = _make_record(0, {"age": 30})

        violations = check_required_field(record, rule)

        assert violations == []

    def test_zero_integer_produces_no_violation(self) -> None:
        """Zero is a valid non-empty value (only None and '' are empty)."""
        rule = _make_rule("count")
        record = _make_record(0, {"count": 0})

        violations = check_required_field(record, rule)

        assert violations == []

    def test_false_boolean_produces_no_violation(self) -> None:
        """False is a valid non-empty value."""
        rule = _make_rule("active")
        record = _make_record(0, {"active": False})

        violations = check_required_field(record, rule)

        assert violations == []

    def test_whitespace_string_produces_no_violation(self) -> None:
        """Whitespace-only strings are not empty strings; only '' is empty."""
        rule = _make_rule("notes")
        record = _make_record(0, {"notes": "   "})

        violations = check_required_field(record, rule)

        assert violations == []

    def test_list_value_produces_no_violation(self) -> None:
        rule = _make_rule("tags")
        record = _make_record(0, {"tags": ["a", "b"]})

        violations = check_required_field(record, rule)

        assert violations == []

    def test_return_type_is_list(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"email": "x@y.com"})

        result = check_required_field(record, rule)

        assert isinstance(result, list)

    def test_violation_is_frozen_dataclass(self) -> None:
        rule = _make_rule("email")
        record = _make_record(0, {"email": None})

        [v] = check_required_field(record, rule)

        assert isinstance(v, Violation)
        with pytest.raises(Exception):
            v.rule_name = "mutated"  # type: ignore[misc]
