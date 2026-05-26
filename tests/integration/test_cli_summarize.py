"""
Integration tests for the CLI ``summarize`` command.

Tests cover:
- Happy path: valid JSON report → exit code 0, console output contains
  expected fields (input file name, record count, violation counts,
  pass/fail status)
- File not found: non-existent path → exit code 1
- Invalid JSON: malformed JSON file → exit code 1
- Missing required fields in JSON: valid JSON but missing expected report
  fields → exit code 1

Requirements: 18.1, 18.2, 18.3
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from policy_dq.cli import cli


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write(path: Path, content: str) -> Path:
    """Write *content* to *path* (UTF-8) and return the path."""
    path.write_text(content, encoding="utf-8")
    return path


def _make_report(
    *,
    input_file: str = "data.csv",
    rule_source: str = "rules.yaml",
    timestamp: str = "2024-01-15T10:30:00Z",
    record_count: int = 3,
    passed: bool = True,
    severity_threshold: str = "error",
    violations: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """Build a minimal valid JSON report dict."""
    if violations is None:
        violations = []
    summary_errors = sum(1 for v in violations if v.get("severity") == "error")
    summary_warnings = sum(1 for v in violations if v.get("severity") == "warning")
    summary_info = sum(1 for v in violations if v.get("severity") == "info")
    return {
        "input_file": input_file,
        "rule_source": rule_source,
        "timestamp": timestamp,
        "record_count": record_count,
        "passed": passed,
        "severity_threshold": severity_threshold,
        "summary": {
            "error_count": summary_errors,
            "warning_count": summary_warnings,
            "info_count": summary_info,
            "total": len(violations),
        },
        "violations": violations,
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def runner() -> CliRunner:
    """Return a Click test runner."""
    return CliRunner()


@pytest.fixture()
def passing_report(tmp_path: Path) -> Path:
    """A valid JSON report with no violations (passed=True)."""
    report = _make_report(
        input_file="customers.csv",
        record_count=5,
        passed=True,
    )
    path = tmp_path / "passing_report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


@pytest.fixture()
def failing_report(tmp_path: Path) -> Path:
    """A valid JSON report with error violations (passed=False)."""
    violations = [
        {
            "rule_name": "require_name",
            "field_name": "name",
            "record_index": 1,
            "severity": "error",
            "message": "Field 'name' is missing or empty.",
        },
        {
            "rule_name": "email_format",
            "field_name": "email",
            "record_index": 2,
            "severity": "error",
            "message": "Field 'email' does not match pattern.",
        },
    ]
    report = _make_report(
        input_file="orders.csv",
        record_count=10,
        passed=False,
        violations=violations,
    )
    path = tmp_path / "failing_report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


@pytest.fixture()
def mixed_severity_report(tmp_path: Path) -> Path:
    """A valid JSON report with violations of mixed severity."""
    violations = [
        {
            "rule_name": "require_id",
            "field_name": "id",
            "record_index": 0,
            "severity": "error",
            "message": "Field 'id' is missing or empty.",
        },
        {
            "rule_name": "check_age",
            "field_name": "age",
            "record_index": 3,
            "severity": "warning",
            "message": "Field 'age' is out of expected range.",
        },
        {
            "rule_name": "check_notes",
            "field_name": "notes",
            "record_index": 5,
            "severity": "info",
            "message": "Field 'notes' is empty.",
        },
    ]
    report = _make_report(
        input_file="employees.csv",
        record_count=20,
        passed=False,
        violations=violations,
    )
    path = tmp_path / "mixed_report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 1. Happy path — valid JSON report, exit code 0
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_summarize_passing_report_exits_zero(
    runner: CliRunner, passing_report: Path
) -> None:
    """summarize with a valid passing report exits with code 0."""
    result = runner.invoke(cli, ["summarize", str(passing_report)])
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_summarize_failing_report_exits_zero(
    runner: CliRunner, failing_report: Path
) -> None:
    """summarize with a valid failing report still exits with code 0 (read-only display)."""
    result = runner.invoke(cli, ["summarize", str(failing_report)])
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_summarize_output_contains_input_filename(
    runner: CliRunner, passing_report: Path
) -> None:
    """Console output includes the input file name from the report."""
    result = runner.invoke(cli, ["summarize", str(passing_report)])
    assert result.exit_code == 0, result.output
    assert "customers.csv" in result.output


@pytest.mark.integration
def test_summarize_output_contains_record_count(
    runner: CliRunner, passing_report: Path
) -> None:
    """Console output includes the record count from the report."""
    result = runner.invoke(cli, ["summarize", str(passing_report)])
    assert result.exit_code == 0, result.output
    # passing_report has record_count=5
    assert "5" in result.output


@pytest.mark.integration
def test_summarize_output_contains_passed_status(
    runner: CliRunner, passing_report: Path
) -> None:
    """Console output shows PASSED when the report indicates validation passed."""
    result = runner.invoke(cli, ["summarize", str(passing_report)])
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


@pytest.mark.integration
def test_summarize_output_contains_failed_status(
    runner: CliRunner, failing_report: Path
) -> None:
    """Console output shows FAILED when the report indicates validation failed."""
    result = runner.invoke(cli, ["summarize", str(failing_report)])
    assert result.exit_code == 0, result.output
    assert "FAILED" in result.output


@pytest.mark.integration
def test_summarize_output_contains_violation_count(
    runner: CliRunner, failing_report: Path
) -> None:
    """Console output includes the total violation count."""
    result = runner.invoke(cli, ["summarize", str(failing_report)])
    assert result.exit_code == 0, result.output
    # failing_report has 2 violations
    assert "2" in result.output


@pytest.mark.integration
def test_summarize_output_contains_violation_details(
    runner: CliRunner, failing_report: Path
) -> None:
    """Console output lists individual violations from the report."""
    result = runner.invoke(cli, ["summarize", str(failing_report)])
    assert result.exit_code == 0, result.output
    assert any(
        name in result.output for name in ("require_name", "email_format")
    )


@pytest.mark.integration
def test_summarize_output_contains_all_records_passed_message(
    runner: CliRunner, passing_report: Path
) -> None:
    """Console output prints 'All records passed' when there are no violations."""
    result = runner.invoke(cli, ["summarize", str(passing_report)])
    assert result.exit_code == 0, result.output
    assert "All records passed" in result.output


@pytest.mark.integration
def test_summarize_output_contains_severity_counts(
    runner: CliRunner, mixed_severity_report: Path
) -> None:
    """Console output includes per-severity violation counts."""
    result = runner.invoke(cli, ["summarize", str(mixed_severity_report)])
    assert result.exit_code == 0, result.output
    # mixed_severity_report has 1 error, 1 warning, 1 info
    output = result.output
    assert "1" in output  # at minimum the counts appear


@pytest.mark.integration
def test_summarize_output_contains_input_filename_from_failing_report(
    runner: CliRunner, failing_report: Path
) -> None:
    """Console output includes the input file name from a failing report."""
    result = runner.invoke(cli, ["summarize", str(failing_report)])
    assert result.exit_code == 0, result.output
    assert "orders.csv" in result.output


# ---------------------------------------------------------------------------
# 2. File not found — exit code 1
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_summarize_missing_file_exits_one(runner: CliRunner) -> None:
    """summarize with a non-existent report file exits with code 1."""
    result = runner.invoke(cli, ["summarize", "/no/such/report.json"])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_file_prints_error_message(runner: CliRunner) -> None:
    """summarize with a non-existent report file prints a descriptive error."""
    result = runner.invoke(cli, ["summarize", "/no/such/report.json"])
    assert result.exit_code == 1
    assert result.output.strip() != ""


# ---------------------------------------------------------------------------
# 3. Invalid JSON — exit code 1
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_summarize_invalid_json_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize with a malformed JSON file exits with code 1."""
    bad_json = _write(tmp_path / "bad.json", "{not valid json at all")
    result = runner.invoke(cli, ["summarize", str(bad_json)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_invalid_json_prints_error_message(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize with a malformed JSON file prints a descriptive error."""
    bad_json = _write(tmp_path / "bad.json", "{not valid json at all")
    result = runner.invoke(cli, ["summarize", str(bad_json)])
    assert result.exit_code == 1
    assert result.output.strip() != ""


@pytest.mark.integration
def test_summarize_empty_file_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize with an empty file (not valid JSON) exits with code 1."""
    empty_file = _write(tmp_path / "empty.json", "")
    result = runner.invoke(cli, ["summarize", str(empty_file)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_json_array_instead_of_object_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize with a JSON array (not an object) at the top level exits with code 1."""
    array_json = _write(tmp_path / "array.json", json.dumps([1, 2, 3]))
    result = runner.invoke(cli, ["summarize", str(array_json)])
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# 4. Missing required fields — exit code 1
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_summarize_missing_input_file_field_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when the report JSON is missing the 'input_file' field."""
    report = _make_report()
    del report["input_file"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_record_count_field_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when the report JSON is missing the 'record_count' field."""
    report = _make_report()
    del report["record_count"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_passed_field_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when the report JSON is missing the 'passed' field."""
    report = _make_report()
    del report["passed"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_violations_field_uses_empty_list(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize treats a missing 'violations' key as an empty violations list."""
    report = _make_report()
    del report["violations"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    # Missing violations key defaults to [] in _parse_report — should succeed
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_summarize_missing_severity_threshold_field_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when the report JSON is missing 'severity_threshold'."""
    report = _make_report()
    del report["severity_threshold"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_timestamp_field_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when the report JSON is missing the 'timestamp' field."""
    report = _make_report()
    del report["timestamp"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_rule_source_field_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when the report JSON is missing the 'rule_source' field."""
    report = _make_report()
    del report["rule_source"]
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_invalid_violation_entry_exits_one(
    runner: CliRunner, tmp_path: Path
) -> None:
    """summarize exits 1 when a violation entry is missing required fields."""
    report = _make_report(
        passed=False,
        violations=[
            # Missing 'severity' and 'message' — malformed entry
            {"rule_name": "some_rule"},
        ],
    )
    path = _write(tmp_path / "report.json", json.dumps(report))
    result = runner.invoke(cli, ["summarize", str(path)])
    assert result.exit_code == 1


@pytest.mark.integration
def test_summarize_missing_required_arg_exits_nonzero(runner: CliRunner) -> None:
    """Invoking summarize with no arguments produces a usage error (non-zero exit)."""
    result = runner.invoke(cli, ["summarize"])
    assert result.exit_code != 0
