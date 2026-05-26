"""
Unit tests for ``validators/uniqueness.py``.

Covers Requirements 10.1 – 10.3:
  10.1  One violation per duplicate record (each occurrence of a duplicate value)
  10.2  No violation when all present field values are unique
  10.3  One violation per record that is missing the target field
"""

from __future__ import annotations

import pytest

from policy_dq.models import Dataset, Record, Rule, RuleType, Severity
from policy_dq.validators.uniqueness import check_uniqueness


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_rule(
    field: str = "id",
    severity: Severity = Severity.ERROR,
) -> Rule:
    return Rule(
        name="test_uniqueness_rule",
        type=RuleType.UNIQUENESS,
        field=field,
        severity=severity,
    )


def _make_dataset(*field_values: object, field: str = "id") -> Dataset:
    """Build a Dataset where each positional arg is the value for *field*."""
    records = tuple(
        Record(index=i, fields={field: v}) for i, v in enumerate(field_values)
    )
    return Dataset(source_file="test.csv", records=records)


def _make_dataset_missing(
    *present_values: object,
    missing_indices: list[int] | None = None,
    field: str = "id",
) -> Dataset:
    """Build a Dataset mixing present and absent field records.

    Records at positions listed in *missing_indices* will not have the field.
    All other positions get the corresponding value from *present_values*.
    """
    missing_indices = missing_indices or []
    records: list[Record] = []
    present_iter = iter(present_values)
    for i in range(len(present_values) + len(missing_indices)):
        if i in missing_indices:
            records.append(Record(index=i, fields={}))
        else:
            records.append(Record(index=i, fields={field: next(present_iter)}))
    return Dataset(source_file="test.csv", records=tuple(records))


# ---------------------------------------------------------------------------
# Requirement 10.1 — one violation per duplicate occurrence
# ---------------------------------------------------------------------------


class TestDuplicateViolations:
    def test_two_identical_values_produce_two_violations(self) -> None:
        dataset = _make_dataset("X", "X")
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 2

    def test_three_identical_values_produce_three_violations(self) -> None:
        dataset = _make_dataset("X", "X", "X")
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 3

    def test_violation_record_indices_match_duplicate_records(self) -> None:
        dataset = _make_dataset("A", "B", "A")
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 2
        indices = {v.record_index for v in violations}
        assert indices == {0, 2}

    def test_violation_message_contains_field_name(self) -> None:
        dataset = _make_dataset("dup", "dup")
        violations = check_uniqueness(dataset, _make_rule(field="email"))
        for v in violations:
            assert "email" in v.message

    def test_violation_message_contains_duplicate_value(self) -> None:
        dataset = _make_dataset("dup_val", "dup_val")
        violations = check_uniqueness(dataset, _make_rule())
        for v in violations:
            assert "dup_val" in v.message

    def test_multiple_distinct_duplicate_groups(self) -> None:
        # "A" appears twice, "B" appears twice → 4 violations total
        dataset = _make_dataset("A", "B", "A", "B")
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 4

    def test_violation_rule_name_matches_rule(self) -> None:
        dataset = _make_dataset(1, 1)
        violations = check_uniqueness(dataset, _make_rule())
        for v in violations:
            assert v.rule_name == "test_uniqueness_rule"

    def test_violation_field_name_matches_rule_field(self) -> None:
        dataset = _make_dataset("x", "x", field="sku")
        violations = check_uniqueness(dataset, _make_rule(field="sku"))
        for v in violations:
            assert v.field_name == "sku"

    def test_violation_severity_inherited_from_rule(self) -> None:
        dataset = _make_dataset("x", "x")
        violations = check_uniqueness(dataset, _make_rule(severity=Severity.WARNING))
        for v in violations:
            assert v.severity == Severity.WARNING

    def test_integer_duplicate_values_produce_violations(self) -> None:
        dataset = _make_dataset(42, 42)
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 2

    def test_none_values_treated_as_duplicates(self) -> None:
        # None is a valid (present) value; two None values are duplicates
        dataset = _make_dataset(None, None)
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 2


# ---------------------------------------------------------------------------
# Requirement 10.2 — no violation when all present values are unique
# ---------------------------------------------------------------------------


class TestAllUnique:
    def test_empty_dataset_no_violations(self) -> None:
        dataset = Dataset(source_file="test.csv", records=())
        assert check_uniqueness(dataset, _make_rule()) == []

    def test_single_record_no_violation(self) -> None:
        dataset = _make_dataset("only_one")
        assert check_uniqueness(dataset, _make_rule()) == []

    def test_all_distinct_values_no_violations(self) -> None:
        dataset = _make_dataset("A", "B", "C", "D")
        assert check_uniqueness(dataset, _make_rule()) == []

    def test_distinct_integers_no_violations(self) -> None:
        dataset = _make_dataset(1, 2, 3, 4, 5)
        assert check_uniqueness(dataset, _make_rule()) == []

    def test_returns_empty_list_type(self) -> None:
        dataset = _make_dataset("unique")
        result = check_uniqueness(dataset, _make_rule())
        assert isinstance(result, list)
        assert result == []


# ---------------------------------------------------------------------------
# Requirement 10.3 — one violation per record missing the field
# ---------------------------------------------------------------------------


class TestMissingField:
    def test_single_missing_field_produces_one_violation(self) -> None:
        dataset = Dataset(
            source_file="test.csv",
            records=(Record(index=0, fields={}),),
        )
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 1

    def test_missing_field_violation_record_index_correct(self) -> None:
        dataset = Dataset(
            source_file="test.csv",
            records=(Record(index=3, fields={}),),
        )
        violations = check_uniqueness(dataset, _make_rule())
        assert violations[0].record_index == 3

    def test_missing_field_violation_message_contains_field_name(self) -> None:
        dataset = Dataset(
            source_file="test.csv",
            records=(Record(index=0, fields={}),),
        )
        violations = check_uniqueness(dataset, _make_rule(field="user_id"))
        assert "user_id" in violations[0].message

    def test_multiple_missing_field_records_produce_multiple_violations(self) -> None:
        records = tuple(Record(index=i, fields={}) for i in range(3))
        dataset = Dataset(source_file="test.csv", records=records)
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 3

    def test_missing_field_violation_severity_inherited_from_rule(self) -> None:
        dataset = Dataset(
            source_file="test.csv",
            records=(Record(index=0, fields={}),),
        )
        violations = check_uniqueness(dataset, _make_rule(severity=Severity.INFO))
        assert violations[0].severity == Severity.INFO

    def test_missing_field_violation_rule_name_matches(self) -> None:
        dataset = Dataset(
            source_file="test.csv",
            records=(Record(index=0, fields={}),),
        )
        violations = check_uniqueness(dataset, _make_rule())
        assert violations[0].rule_name == "test_uniqueness_rule"


# ---------------------------------------------------------------------------
# Mixed scenarios — missing + duplicate records together
# ---------------------------------------------------------------------------


class TestMixedScenarios:
    def test_missing_and_duplicate_records_both_produce_violations(self) -> None:
        # Record 0: missing field → 1 violation
        # Record 1: value "X" → duplicate with record 2 → 1 violation
        # Record 2: value "X" → duplicate with record 1 → 1 violation
        records = (
            Record(index=0, fields={}),
            Record(index=1, fields={"id": "X"}),
            Record(index=2, fields={"id": "X"}),
        )
        dataset = Dataset(source_file="test.csv", records=records)
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 3

    def test_unique_present_values_with_missing_records(self) -> None:
        # Record 0: missing → 1 violation
        # Record 1: "A" (unique) → no violation
        # Record 2: "B" (unique) → no violation
        records = (
            Record(index=0, fields={}),
            Record(index=1, fields={"id": "A"}),
            Record(index=2, fields={"id": "B"}),
        )
        dataset = Dataset(source_file="test.csv", records=records)
        violations = check_uniqueness(dataset, _make_rule())
        assert len(violations) == 1
        assert violations[0].record_index == 0

    def test_returns_list_for_all_scenarios(self) -> None:
        dataset = _make_dataset("A", "A", "B")
        result = check_uniqueness(dataset, _make_rule())
        assert isinstance(result, list)
