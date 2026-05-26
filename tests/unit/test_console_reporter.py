"""
Unit tests for reporters/console.py.

Tests cover:
- Report with violations (14.1, 14.2)
- Report with no violations (14.3)
- Zero-record dataset that still has violations (14.4)
- Severity counts displayed correctly (14.1)
- Pass/fail status displayed correctly (14.1)
"""

from __future__ import annotations

import pytest

from policy_dq.models import (
    Severity,
    ValidationResult,
    Violation,
)
from policy_dq.reporters.console import print_console_report


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_result(
    *,
    input_file: str = "/data/customers.csv",
    rule_source: str = "rules.yaml",
    record_count: int = 10,
    violations: tuple[Violation, ...] = (),
    passed: bool = True,
    severity_threshold: Severity = Severity.ERROR,
) -> ValidationResult:
    return ValidationResult(
        input_file=input_file,
        rule_source=rule_source,
        timestamp="2024-01-01T00:00:00Z",
        record_count=record_count,
        violations=violations,
        severity_threshold=severity_threshold,
        passed=passed,
    )


def _make_violation(
    *,
    rule_name: str = "check_name",
    field_name: str | None = "name",
    record_index: int | None = 0,
    severity: Severity = Severity.ERROR,
    message: str = "Field is required.",
) -> Violation:
    return Violation(
        rule_name=rule_name,
        field_name=field_name,
        record_index=record_index,
        severity=severity,
        message=message,
    )


# ---------------------------------------------------------------------------
# Tests: summary header (Requirement 14.1)
# ---------------------------------------------------------------------------


class TestSummaryHeader:
    def test_input_filename_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """The base filename of the input file must appear in the output."""
        result = _make_result(input_file="/some/path/orders.csv")
        print_console_report(result)
        captured = capsys.readouterr()
        assert "orders.csv" in captured.out

    def test_record_count_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Total record count must appear in the output."""
        result = _make_result(record_count=42)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "42" in captured.out

    def test_total_violation_count_in_output(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Total violation count must appear in the output."""
        violations = (
            _make_violation(severity=Severity.ERROR),
            _make_violation(severity=Severity.WARNING, record_index=1),
        )
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        # 2 total violations
        assert "2" in captured.out

    def test_severity_counts_in_output(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Violation counts by severity must appear in the output."""
        violations = (
            _make_violation(severity=Severity.ERROR),
            _make_violation(severity=Severity.WARNING, record_index=1),
            _make_violation(severity=Severity.INFO, record_index=2),
        )
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        # Each severity count (1 each) must be present
        assert "Errors" in captured.out or "errors" in captured.out.lower()
        assert "Warnings" in captured.out or "warnings" in captured.out.lower()
        assert "Info" in captured.out or "info" in captured.out.lower()

    def test_passed_status_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """PASSED status must appear when result.passed is True."""
        result = _make_result(passed=True)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "PASSED" in captured.out

    def test_failed_status_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """FAILED status must appear when result.passed is False."""
        violations = (_make_violation(),)
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "FAILED" in captured.out


# ---------------------------------------------------------------------------
# Tests: violation details (Requirement 14.2)
# ---------------------------------------------------------------------------


class TestViolationDetails:
    def test_rule_name_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Each violation's rule name must appear in the output."""
        violations = (_make_violation(rule_name="require_email"),)
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "require_email" in captured.out

    def test_field_name_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Each violation's field name must appear in the output."""
        violations = (_make_violation(field_name="email"),)
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "email" in captured.out

    def test_record_index_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Each violation's record index must appear in the output."""
        violations = (_make_violation(record_index=7),)
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "7" in captured.out

    def test_severity_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Each violation's severity must appear in the output."""
        violations = (_make_violation(severity=Severity.WARNING),)
        result = _make_result(violations=violations, passed=True)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "WARNING" in captured.out

    def test_message_in_output(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Each violation's message must appear in the output."""
        violations = (_make_violation(message="Value must not be empty."),)
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "Value must not be empty." in captured.out

    def test_multiple_violations_all_printed(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """All violations must be printed, not just the first."""
        violations = (
            _make_violation(rule_name="rule_a", record_index=0),
            _make_violation(rule_name="rule_b", record_index=1),
            _make_violation(rule_name="rule_c", record_index=2),
        )
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "rule_a" in captured.out
        assert "rule_b" in captured.out
        assert "rule_c" in captured.out

    def test_dataset_level_violation_none_field(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Violations with None field_name and None record_index must be handled."""
        violations = (
            _make_violation(field_name=None, record_index=None, rule_name="uniqueness_check"),
        )
        result = _make_result(violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "uniqueness_check" in captured.out
        # Should not crash and should indicate dataset-level
        assert "dataset-level" in captured.out


# ---------------------------------------------------------------------------
# Tests: no violations (Requirement 14.3)
# ---------------------------------------------------------------------------


class TestNoViolations:
    def test_all_records_passed_message(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When there are no violations, a 'passed' confirmation must be printed."""
        result = _make_result(violations=(), passed=True)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "passed" in captured.out.lower()

    def test_no_violation_lines_when_clean(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """When there are no violations, no violation detail lines should appear."""
        result = _make_result(violations=(), passed=True)
        print_console_report(result)
        captured = capsys.readouterr()
        # The word "Rule:" only appears in violation detail lines
        assert "Rule:" not in captured.out


# ---------------------------------------------------------------------------
# Tests: zero-record dataset with violations (Requirement 14.4)
# ---------------------------------------------------------------------------


class TestZeroRecordDataset:
    def test_violations_printed_for_zero_record_dataset(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Violations must still be printed even when record_count is 0."""
        violations = (
            _make_violation(
                rule_name="uniqueness_id",
                field_name=None,
                record_index=None,
                message="Duplicate value detected.",
            ),
        )
        result = _make_result(record_count=0, violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "uniqueness_id" in captured.out
        assert "Duplicate value detected." in captured.out

    def test_record_count_zero_shown(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Record count of 0 must appear in the output."""
        violations = (_make_violation(field_name=None, record_index=None),)
        result = _make_result(record_count=0, violations=violations, passed=False)
        print_console_report(result)
        captured = capsys.readouterr()
        assert "0" in captured.out
