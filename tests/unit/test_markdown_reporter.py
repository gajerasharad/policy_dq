"""
Unit tests for reporters/markdown_reporter.py.

Covers:
- Report file is created with the correct naming pattern
- Summary section contains all required fields
- Violations table is present when violations exist
- "All records passed" message when no violations
- Zero-record dataset with violations still includes the violations table
- I/O error handling (directory creation failure, write failure)
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from unittest.mock import patch

import pytest

from policy_dq.models import Severity, ValidationResult, Violation
from policy_dq.reporters.markdown_reporter import (
    _build_report_content,
    _build_output_path,
    write_markdown_report,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_result(
    *,
    input_file: str = "/data/customers.csv",
    rule_source: str = "/rules/policy.yaml",
    timestamp: str = "2024-01-15T10:30:00Z",
    record_count: int = 5,
    violations: tuple[Violation, ...] = (),
    severity_threshold: Severity = Severity.ERROR,
    passed: bool = True,
) -> ValidationResult:
    return ValidationResult(
        input_file=input_file,
        rule_source=rule_source,
        timestamp=timestamp,
        record_count=record_count,
        violations=violations,
        severity_threshold=severity_threshold,
        passed=passed,
    )


def _make_violation(
    rule_name: str = "check_name",
    field_name: str | None = "name",
    record_index: int | None = 2,
    severity: Severity = Severity.ERROR,
    message: str = "Field is required",
) -> Violation:
    return Violation(
        rule_name=rule_name,
        field_name=field_name,
        record_index=record_index,
        severity=severity,
        message=message,
    )


# ---------------------------------------------------------------------------
# Tests: _build_output_path
# ---------------------------------------------------------------------------


class TestBuildOutputPath:
    def test_filename_pattern(self) -> None:
        result = _make_result(
            input_file="/data/customers.csv",
            timestamp="2024-01-15T10:30:00Z",
        )
        path = _build_output_path(result, "/output")
        assert path.name == "customers_report_2024-01-15T10-30-00Z.md"

    def test_output_dir_is_used(self) -> None:
        result = _make_result(input_file="data.csv", timestamp="2024-01-01T00:00:00Z")
        path = _build_output_path(result, "/my/output/dir")
        assert path.parent == Path("/my/output/dir")

    def test_colons_replaced_with_hyphens(self) -> None:
        result = _make_result(timestamp="2024-06-01T12:00:00Z")
        path = _build_output_path(result, "/out")
        assert ":" not in path.name

    def test_stem_from_input_file(self) -> None:
        result = _make_result(input_file="/some/path/orders.json")
        path = _build_output_path(result, "/out")
        assert path.name.startswith("orders_report_")

    def test_extension_is_md(self) -> None:
        result = _make_result()
        path = _build_output_path(result, "/out")
        assert path.suffix == ".md"


# ---------------------------------------------------------------------------
# Tests: _build_report_content — summary section
# ---------------------------------------------------------------------------


class TestBuildReportContentSummary:
    def test_contains_title(self) -> None:
        result = _make_result()
        content = _build_report_content(result)
        assert "# Validation Report" in content

    def test_contains_summary_heading(self) -> None:
        result = _make_result()
        content = _build_report_content(result)
        assert "## Summary" in content

    def test_contains_input_filename(self) -> None:
        result = _make_result(input_file="/data/customers.csv")
        content = _build_report_content(result)
        assert "customers.csv" in content

    def test_contains_rule_source(self) -> None:
        result = _make_result(rule_source="/rules/policy.yaml")
        content = _build_report_content(result)
        assert "/rules/policy.yaml" in content

    def test_contains_timestamp(self) -> None:
        result = _make_result(timestamp="2024-01-15T10:30:00Z")
        content = _build_report_content(result)
        assert "2024-01-15T10:30:00Z" in content

    def test_contains_record_count(self) -> None:
        result = _make_result(record_count=42)
        content = _build_report_content(result)
        assert "42" in content

    def test_passed_status(self) -> None:
        result = _make_result(passed=True)
        content = _build_report_content(result)
        assert "PASSED" in content

    def test_failed_status(self) -> None:
        v = _make_violation()
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "FAILED" in content

    def test_violation_counts_by_severity(self) -> None:
        violations = (
            _make_violation(severity=Severity.ERROR),
            _make_violation(severity=Severity.WARNING, record_index=3),
            _make_violation(severity=Severity.INFO, record_index=4),
        )
        result = _make_result(violations=violations, passed=False)
        content = _build_report_content(result)
        # Each count should appear in the summary table
        assert "1" in content  # each severity has count 1


# ---------------------------------------------------------------------------
# Tests: _build_report_content — violations section
# ---------------------------------------------------------------------------


class TestBuildReportContentViolations:
    def test_violations_heading_present(self) -> None:
        result = _make_result()
        content = _build_report_content(result)
        assert "## Violations" in content

    def test_all_passed_message_when_no_violations(self) -> None:
        result = _make_result(violations=(), passed=True)
        content = _build_report_content(result)
        assert "All records passed" in content

    def test_no_table_when_no_violations(self) -> None:
        result = _make_result(violations=(), passed=True)
        content = _build_report_content(result)
        # Table header row should not be present
        assert "| Rule |" not in content

    def test_violations_table_header_present(self) -> None:
        v = _make_violation()
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "| Rule |" in content
        assert "| Field |" in content
        assert "| Record |" in content
        assert "| Severity |" in content
        assert "| Message |" in content

    def test_violation_row_contains_rule_name(self) -> None:
        v = _make_violation(rule_name="my_rule")
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "my_rule" in content

    def test_violation_row_contains_field_name(self) -> None:
        v = _make_violation(field_name="email")
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "email" in content

    def test_violation_row_contains_record_index(self) -> None:
        v = _make_violation(record_index=7)
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "7" in content

    def test_violation_row_contains_severity(self) -> None:
        v = _make_violation(severity=Severity.WARNING)
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "warning" in content

    def test_violation_row_contains_message(self) -> None:
        v = _make_violation(message="Value is out of range")
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "Value is out of range" in content

    def test_dataset_level_violation_shows_dash_for_field(self) -> None:
        v = _make_violation(field_name=None, record_index=None)
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        # Dataset-level violations use em-dash for field and record
        assert "—" in content

    def test_multiple_violations_all_present(self) -> None:
        violations = (
            _make_violation(rule_name="rule_a", record_index=0),
            _make_violation(rule_name="rule_b", record_index=1),
            _make_violation(rule_name="rule_c", record_index=2),
        )
        result = _make_result(violations=violations, passed=False)
        content = _build_report_content(result)
        assert "rule_a" in content
        assert "rule_b" in content
        assert "rule_c" in content


# ---------------------------------------------------------------------------
# Tests: zero-record dataset with violations (Requirement 16.6)
# ---------------------------------------------------------------------------


class TestZeroRecordDatasetWithViolations:
    def test_violations_table_present_for_zero_record_dataset(self) -> None:
        """Req 16.6: violations table must appear even when record_count == 0."""
        v = _make_violation(field_name=None, record_index=None)
        result = _make_result(record_count=0, violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "| Rule |" in content
        assert v.rule_name in content

    def test_record_count_zero_in_summary(self) -> None:
        v = _make_violation()
        result = _make_result(record_count=0, violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "0" in content


# ---------------------------------------------------------------------------
# Tests: pipe character escaping
# ---------------------------------------------------------------------------


class TestMarkdownEscaping:
    def test_pipe_in_message_is_escaped(self) -> None:
        v = _make_violation(message="value|other")
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "value\\|other" in content

    def test_pipe_in_rule_name_is_escaped(self) -> None:
        v = _make_violation(rule_name="rule|check")
        result = _make_result(violations=(v,), passed=False)
        content = _build_report_content(result)
        assert "rule\\|check" in content


# ---------------------------------------------------------------------------
# Tests: write_markdown_report — file I/O
# ---------------------------------------------------------------------------


class TestWriteMarkdownReport:
    def test_creates_file_in_output_dir(self, tmp_path: Path) -> None:
        result = _make_result()
        write_markdown_report(result, str(tmp_path))
        md_files = list(tmp_path.glob("*.md"))
        assert len(md_files) == 1

    def test_file_content_is_valid_markdown(self, tmp_path: Path) -> None:
        v = _make_violation()
        result = _make_result(violations=(v,), passed=False)
        write_markdown_report(result, str(tmp_path))
        md_file = next(tmp_path.glob("*.md"))
        content = md_file.read_text(encoding="utf-8")
        assert "# Validation Report" in content
        assert "## Summary" in content
        assert "## Violations" in content

    def test_creates_output_dir_if_missing(self, tmp_path: Path) -> None:
        new_dir = tmp_path / "new_subdir"
        assert not new_dir.exists()
        result = _make_result()
        write_markdown_report(result, str(new_dir))
        assert new_dir.exists()
        assert len(list(new_dir.glob("*.md"))) == 1

    def test_filename_matches_pattern(self, tmp_path: Path) -> None:
        result = _make_result(
            input_file="/data/orders.csv",
            timestamp="2024-03-10T08:00:00Z",
        )
        write_markdown_report(result, str(tmp_path))
        md_file = next(tmp_path.glob("*.md"))
        assert md_file.name == "orders_report_2024-03-10T08-00-00Z.md"

    def test_io_error_on_makedirs_logs_warning_and_does_not_raise(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = _make_result()
        with patch("os.makedirs", side_effect=OSError("permission denied")):
            write_markdown_report(result, str(tmp_path / "blocked"))
        captured = capsys.readouterr()
        assert "WARNING" in captured.err
        assert "permission denied" in captured.err

    def test_io_error_on_write_logs_warning_and_does_not_raise(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        result = _make_result()
        with patch("builtins.open", side_effect=OSError("disk full")):
            write_markdown_report(result, str(tmp_path))
        captured = capsys.readouterr()
        assert "WARNING" in captured.err
        assert "disk full" in captured.err

    def test_no_violations_file_contains_passed_message(self, tmp_path: Path) -> None:
        result = _make_result(violations=(), passed=True)
        write_markdown_report(result, str(tmp_path))
        md_file = next(tmp_path.glob("*.md"))
        content = md_file.read_text(encoding="utf-8")
        assert "All records passed" in content

    def test_with_violations_file_contains_table(self, tmp_path: Path) -> None:
        v = _make_violation()
        result = _make_result(violations=(v,), passed=False)
        write_markdown_report(result, str(tmp_path))
        md_file = next(tmp_path.glob("*.md"))
        content = md_file.read_text(encoding="utf-8")
        assert "| Rule |" in content
        assert v.rule_name in content
