"""
Unit tests for reporters/json_reporter.py.

Tests cover:
- Valid JSON output written to the correct location (15.1, 15.3, 15.4)
- Correct filename pattern (15.2)
- I/O error handling — no exception raised (15.6)
- Output directory created when it does not exist (15.1)
- JSON content matches the design schema (15.3)
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from policy_dq.models import (
    Severity,
    ValidationResult,
    Violation,
)
from policy_dq.reporters.json_reporter import write_json_report


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_result(
    *,
    input_file: str = "/data/customers.csv",
    rule_source: str = "rules.yaml",
    timestamp: str = "2024-06-15T12:30:00Z",
    record_count: int = 10,
    violations: tuple[Violation, ...] = (),
    passed: bool = True,
    severity_threshold: Severity = Severity.ERROR,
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


def _find_report_file(output_dir: str) -> Path:
    """Return the single JSON report file written to *output_dir*."""
    files = list(Path(output_dir).glob("*.json"))
    assert len(files) == 1, f"Expected 1 JSON file, found {len(files)}: {files}"
    return files[0]


# ---------------------------------------------------------------------------
# Tests: file creation and output directory (Requirement 15.1)
# ---------------------------------------------------------------------------


class TestFileCreation:
    def test_report_file_is_created(self, tmp_path: Path) -> None:
        """A JSON report file must be created in the output directory."""
        result = _make_result()
        write_json_report(result, str(tmp_path))
        files = list(tmp_path.glob("*.json"))
        assert len(files) == 1

    def test_output_directory_created_if_missing(self, tmp_path: Path) -> None:
        """The output directory must be created if it does not exist."""
        new_dir = tmp_path / "reports" / "subdir"
        assert not new_dir.exists()
        result = _make_result()
        write_json_report(result, str(new_dir))
        assert new_dir.exists()
        files = list(new_dir.glob("*.json"))
        assert len(files) == 1


# ---------------------------------------------------------------------------
# Tests: filename pattern (Requirement 15.2)
# ---------------------------------------------------------------------------


class TestFilenamePattern:
    def test_filename_contains_input_stem(self, tmp_path: Path) -> None:
        """Filename must start with the input file stem."""
        result = _make_result(input_file="/data/orders.csv")
        write_json_report(result, str(tmp_path))
        report = _find_report_file(str(tmp_path))
        assert report.name.startswith("orders_report_")

    def test_filename_contains_timestamp(self, tmp_path: Path) -> None:
        """Filename must contain the timestamp from the result."""
        result = _make_result(timestamp="2024-06-15T12:30:00Z")
        write_json_report(result, str(tmp_path))
        report = _find_report_file(str(tmp_path))
        # Colons are replaced with hyphens for cross-platform safety
        assert "2024-06-15T12" in report.name or "2024-06-15" in report.name

    def test_filename_ends_with_json(self, tmp_path: Path) -> None:
        """Filename must end with .json extension."""
        result = _make_result()
        write_json_report(result, str(tmp_path))
        report = _find_report_file(str(tmp_path))
        assert report.suffix == ".json"

    def test_filename_pattern_full(self, tmp_path: Path) -> None:
        """Filename must match the full pattern {stem}_report_{timestamp}.json."""
        result = _make_result(
            input_file="sales_data.csv",
            timestamp="2024-01-01T00:00:00Z",
        )
        write_json_report(result, str(tmp_path))
        report = _find_report_file(str(tmp_path))
        # Colons replaced with hyphens
        assert report.name == "sales_data_report_2024-01-01T00-00-00Z.json"


# ---------------------------------------------------------------------------
# Tests: JSON content schema (Requirement 15.3, 15.4)
# ---------------------------------------------------------------------------


class TestJsonContent:
    def _load_report(self, tmp_path: Path) -> dict:
        report_path = _find_report_file(str(tmp_path))
        with open(report_path, encoding="utf-8") as fh:
            return json.load(fh)

    def test_top_level_fields_present(self, tmp_path: Path) -> None:
        """All required top-level fields must be present in the JSON output."""
        result = _make_result()
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        required_keys = {
            "input_file",
            "rule_source",
            "timestamp",
            "record_count",
            "passed",
            "severity_threshold",
            "summary",
            "violations",
        }
        assert required_keys.issubset(data.keys())

    def test_input_file_value(self, tmp_path: Path) -> None:
        """input_file field must match the result's input_file."""
        result = _make_result(input_file="/data/customers.csv")
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["input_file"] == "/data/customers.csv"

    def test_rule_source_value(self, tmp_path: Path) -> None:
        """rule_source field must match the result's rule_source."""
        result = _make_result(rule_source="rules/policy.yaml")
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["rule_source"] == "rules/policy.yaml"

    def test_timestamp_value(self, tmp_path: Path) -> None:
        """timestamp field must match the result's timestamp."""
        result = _make_result(timestamp="2024-06-15T12:30:00Z")
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["timestamp"] == "2024-06-15T12:30:00Z"

    def test_record_count_value(self, tmp_path: Path) -> None:
        """record_count field must match the result's record_count."""
        result = _make_result(record_count=42)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["record_count"] == 42

    def test_passed_true(self, tmp_path: Path) -> None:
        """passed field must be True when result.passed is True."""
        result = _make_result(passed=True)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["passed"] is True

    def test_passed_false(self, tmp_path: Path) -> None:
        """passed field must be False when result.passed is False."""
        violations = (_make_violation(),)
        result = _make_result(violations=violations, passed=False)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["passed"] is False

    def test_severity_threshold_value(self, tmp_path: Path) -> None:
        """severity_threshold must be serialized as its string value."""
        result = _make_result(severity_threshold=Severity.WARNING)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["severity_threshold"] == "warning"

    def test_summary_fields(self, tmp_path: Path) -> None:
        """summary must contain error_count, warning_count, info_count, total."""
        violations = (
            _make_violation(severity=Severity.ERROR),
            _make_violation(severity=Severity.WARNING, record_index=1),
            _make_violation(severity=Severity.INFO, record_index=2),
        )
        result = _make_result(violations=violations, passed=False)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        summary = data["summary"]
        assert summary["error_count"] == 1
        assert summary["warning_count"] == 1
        assert summary["info_count"] == 1
        assert summary["total"] == 3

    def test_empty_violations_list(self, tmp_path: Path) -> None:
        """violations must be an empty list when there are no violations."""
        result = _make_result(violations=(), passed=True)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert data["violations"] == []

    def test_violation_fields(self, tmp_path: Path) -> None:
        """Each violation dict must contain all required fields."""
        violations = (
            _make_violation(
                rule_name="require_email",
                field_name="email",
                record_index=3,
                severity=Severity.ERROR,
                message="Field is required.",
            ),
        )
        result = _make_result(violations=violations, passed=False)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert len(data["violations"]) == 1
        v = data["violations"][0]
        assert v["rule_name"] == "require_email"
        assert v["field_name"] == "email"
        assert v["record_index"] == 3
        assert v["severity"] == "error"
        assert v["message"] == "Field is required."

    def test_violation_null_field_name(self, tmp_path: Path) -> None:
        """field_name must serialize as null when it is None."""
        violations = (_make_violation(field_name=None, record_index=None),)
        result = _make_result(violations=violations, passed=False)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        v = data["violations"][0]
        assert v["field_name"] is None
        assert v["record_index"] is None

    def test_output_is_valid_json(self, tmp_path: Path) -> None:
        """The written file must be parseable as valid JSON (15.4)."""
        violations = (
            _make_violation(),
            _make_violation(severity=Severity.WARNING, record_index=1),
        )
        result = _make_result(violations=violations, passed=False)
        write_json_report(result, str(tmp_path))
        report_path = _find_report_file(str(tmp_path))
        # json.load raises if the file is not valid JSON
        with open(report_path, encoding="utf-8") as fh:
            parsed = json.load(fh)
        assert isinstance(parsed, dict)

    def test_multiple_violations_all_serialized(self, tmp_path: Path) -> None:
        """All violations must appear in the JSON output."""
        violations = tuple(
            _make_violation(rule_name=f"rule_{i}", record_index=i)
            for i in range(5)
        )
        result = _make_result(violations=violations, passed=False)
        write_json_report(result, str(tmp_path))
        data = self._load_report(tmp_path)
        assert len(data["violations"]) == 5
        rule_names = {v["rule_name"] for v in data["violations"]}
        assert rule_names == {f"rule_{i}" for i in range(5)}


# ---------------------------------------------------------------------------
# Tests: I/O error handling (Requirement 15.6)
# ---------------------------------------------------------------------------


class TestIOErrorHandling:
    def test_no_exception_on_write_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A write failure must not raise an exception (15.6)."""
        result = _make_result()
        with patch("builtins.open", side_effect=OSError("disk full")):
            # Must not raise
            write_json_report(result, str(tmp_path))
        captured = capsys.readouterr()
        assert "WARNING" in captured.err

    def test_warning_logged_to_stderr_on_write_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A warning must be written to stderr when the write fails."""
        result = _make_result()
        with patch("builtins.open", side_effect=OSError("permission denied")):
            write_json_report(result, str(tmp_path))
        captured = capsys.readouterr()
        assert "WARNING" in captured.err
        assert captured.out == ""

    def test_no_exception_on_mkdir_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A directory creation failure must not raise an exception."""
        result = _make_result()
        with patch("os.makedirs", side_effect=OSError("permission denied")):
            # Must not raise
            write_json_report(result, str(tmp_path / "new_dir"))
        captured = capsys.readouterr()
        assert "WARNING" in captured.err

    def test_warning_logged_to_stderr_on_mkdir_failure(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A warning must be written to stderr when directory creation fails."""
        result = _make_result()
        with patch("os.makedirs", side_effect=OSError("read-only filesystem")):
            write_json_report(result, str(tmp_path / "new_dir"))
        captured = capsys.readouterr()
        assert "WARNING" in captured.err
        assert captured.out == ""
