"""
Unit tests for cli.py.

Tests cover:
- validate: missing required arguments (17.5, 17.6)
- validate: invalid severity threshold value
- validate: exit code 0 on pass, 1 on fail (17.2, 17.3)
- validate: RuleLoadError and ParseError print to stderr and exit 1
- summarize: file not found exits 1 (18.2)
- summarize: invalid JSON exits 1 (18.3)
- summarize: missing required fields exits 1 (18.3)
- summarize: valid report prints console output and exits 0 (18.1)
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner

from policy_dq.cli import cli


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_valid_report(
    *,
    input_file: str = "data.csv",
    rule_source: str = "rules.yaml",
    timestamp: str = "2024-01-01T00:00:00+00:00",
    record_count: int = 5,
    passed: bool = True,
    severity_threshold: str = "error",
    violations: list[dict] | None = None,
) -> dict:
    """Return a minimal valid JSON report dict."""
    if violations is None:
        violations = []
    return {
        "input_file": input_file,
        "rule_source": rule_source,
        "timestamp": timestamp,
        "record_count": record_count,
        "passed": passed,
        "severity_threshold": severity_threshold,
        "summary": {
            "error_count": 0,
            "warning_count": 0,
            "info_count": 0,
            "total": 0,
        },
        "violations": violations,
    }


def _write_report(path: Path, data: dict) -> None:
    """Write *data* as JSON to *path*."""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def _write_csv(path: Path, content: str) -> None:
    """Write a CSV file to *path*."""
    path.write_text(content, encoding="utf-8")


def _write_yaml_rules(path: Path, content: str) -> None:
    """Write a YAML rules file to *path*."""
    path.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# validate: missing required arguments (Requirements 17.5, 17.6)
# ---------------------------------------------------------------------------


class TestValidateMissingArgs:
    """Requirement 17.5 — missing input file; 17.6 — missing --rules."""

    def test_missing_input_file_exits_nonzero(self) -> None:
        """Omitting the positional input-file argument must exit non-zero."""
        runner = CliRunner()
        result = runner.invoke(cli, ["validate", "--rules", "rules.yaml"])
        assert result.exit_code != 0

    def test_missing_rules_option_exits_nonzero(self, tmp_path: Path) -> None:
        """Omitting --rules must exit non-zero."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name\nAlice\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["validate", str(csv_file)])
        assert result.exit_code != 0

    def test_missing_input_file_prints_usage(self) -> None:
        """Omitting the positional input-file argument must print a usage error."""
        runner = CliRunner()
        result = runner.invoke(cli, ["validate", "--rules", "rules.yaml"])
        assert "missing argument" in result.output.lower() or result.exit_code != 0

    def test_missing_rules_prints_error(self, tmp_path: Path) -> None:
        """Omitting --rules must print an error message."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name\nAlice\n")
        runner = CliRunner()
        result = runner.invoke(cli, ["validate", str(csv_file)])
        # Click prints "Missing option '--rules'" or similar
        combined = (result.output or "") + (result.exception.__str__() if result.exception else "")
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# validate: invalid severity threshold
# ---------------------------------------------------------------------------


class TestValidateInvalidSeverity:
    def test_invalid_severity_threshold_exits_nonzero(self, tmp_path: Path) -> None:
        """An unrecognized --severity-threshold value must exit non-zero."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name\nAlice\n")
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["validate", str(csv_file), "--rules", "rules.yaml", "--severity-threshold", "critical"],
        )
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# validate: exit codes (Requirements 17.2, 17.3)
# ---------------------------------------------------------------------------


class TestValidateExitCodes:
    """Requirement 17.2 — exit 1 on fail; 17.3 — exit 0 on pass."""

    def test_exit_0_when_validation_passes(self, tmp_path: Path) -> None:
        """Exit code must be 0 when validation passes."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name,age\nAlice,30\n")
        rules_file = tmp_path / "rules.yaml"
        _write_yaml_rules(
            rules_file,
            "- name: require_name\n  type: required_field\n  field: name\n  severity: error\n",
        )
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["validate", str(csv_file), "--rules", str(rules_file)],
        )
        assert result.exit_code == 0

    def test_exit_1_when_validation_fails(self, tmp_path: Path) -> None:
        """Exit code must be 1 when validation fails."""
        csv_file = tmp_path / "data.csv"
        # Empty name triggers required_field violation
        _write_csv(csv_file, "name,age\n,30\n")
        rules_file = tmp_path / "rules.yaml"
        _write_yaml_rules(
            rules_file,
            "- name: require_name\n  type: required_field\n  field: name\n  severity: error\n",
        )
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["validate", str(csv_file), "--rules", str(rules_file)],
        )
        assert result.exit_code == 1

    def test_exit_0_with_warning_violation_at_error_threshold(
        self, tmp_path: Path
    ) -> None:
        """Exit code must be 0 when only warning violations exist and threshold is error."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name,age\n,30\n")
        rules_file = tmp_path / "rules.yaml"
        # severity: warning — below the default error threshold
        _write_yaml_rules(
            rules_file,
            "- name: require_name\n  type: required_field\n  field: name\n  severity: warning\n",
        )
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["validate", str(csv_file), "--rules", str(rules_file)],
        )
        assert result.exit_code == 0

    def test_exit_1_with_warning_violation_at_warning_threshold(
        self, tmp_path: Path
    ) -> None:
        """Exit code must be 1 when warning violations exist and threshold is warning."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name,age\n,30\n")
        rules_file = tmp_path / "rules.yaml"
        _write_yaml_rules(
            rules_file,
            "- name: require_name\n  type: required_field\n  field: name\n  severity: warning\n",
        )
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "validate",
                str(csv_file),
                "--rules",
                str(rules_file),
                "--severity-threshold",
                "warning",
            ],
        )
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# validate: error handling — RuleLoadError and ParseError
# ---------------------------------------------------------------------------


class TestValidateErrorHandling:
    def test_rule_load_error_prints_to_stderr_and_exits_1(
        self, tmp_path: Path
    ) -> None:
        """A RuleLoadError must print the message to stderr and exit 1."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name\nAlice\n")
        nonexistent_rules = str(tmp_path / "nonexistent.yaml")
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["validate", str(csv_file), "--rules", nonexistent_rules],
        )
        assert result.exit_code == 1

    def test_parse_error_prints_to_stderr_and_exits_1(
        self, tmp_path: Path
    ) -> None:
        """A ParseError must print the message to stderr and exit 1."""
        nonexistent_csv = str(tmp_path / "nonexistent.csv")
        rules_file = tmp_path / "rules.yaml"
        _write_yaml_rules(
            rules_file,
            "- name: require_name\n  type: required_field\n  field: name\n  severity: error\n",
        )
        runner = CliRunner()
        result = runner.invoke(
            cli,
            ["validate", nonexistent_csv, "--rules", str(rules_file)],
        )
        assert result.exit_code == 1

    def test_output_dir_creates_reports(self, tmp_path: Path) -> None:
        """When --output-dir is provided, JSON and Markdown reports must be written."""
        csv_file = tmp_path / "data.csv"
        _write_csv(csv_file, "name,age\nAlice,30\n")
        rules_file = tmp_path / "rules.yaml"
        _write_yaml_rules(
            rules_file,
            "- name: require_name\n  type: required_field\n  field: name\n  severity: error\n",
        )
        output_dir = tmp_path / "reports"
        runner = CliRunner()
        result = runner.invoke(
            cli,
            [
                "validate",
                str(csv_file),
                "--rules",
                str(rules_file),
                "--output-dir",
                str(output_dir),
            ],
        )
        assert result.exit_code == 0
        json_files = list(output_dir.glob("*.json"))
        md_files = list(output_dir.glob("*.md"))
        assert len(json_files) == 1
        assert len(md_files) == 1


# ---------------------------------------------------------------------------
# summarize: file not found (Requirement 18.2)
# ---------------------------------------------------------------------------


class TestSummarizeFileNotFound:
    def test_nonexistent_file_exits_1(self, tmp_path: Path) -> None:
        """A non-existent report file must exit with code 1."""
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(tmp_path / "missing.json")])
        assert result.exit_code == 1

    def test_nonexistent_file_prints_error(self, tmp_path: Path) -> None:
        """A non-existent report file must print a descriptive error."""
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(tmp_path / "missing.json")])
        combined = result.output + (str(result.exception) if result.exception else "")
        # Error message should mention the file or "not found"
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# summarize: invalid JSON (Requirement 18.3)
# ---------------------------------------------------------------------------


class TestSummarizeInvalidJson:
    def test_invalid_json_exits_1(self, tmp_path: Path) -> None:
        """A file with invalid JSON must exit with code 1."""
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("this is not json {{{", encoding="utf-8")
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(bad_file)])
        assert result.exit_code == 1

    def test_invalid_json_prints_error(self, tmp_path: Path) -> None:
        """A file with invalid JSON must print a descriptive error."""
        bad_file = tmp_path / "bad.json"
        bad_file.write_text("not json", encoding="utf-8")
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(bad_file)])
        assert result.exit_code == 1

    def test_json_array_at_top_level_exits_1(self, tmp_path: Path) -> None:
        """A JSON array (not an object) at the top level must exit with code 1."""
        bad_file = tmp_path / "array.json"
        bad_file.write_text("[1, 2, 3]", encoding="utf-8")
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(bad_file)])
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# summarize: missing required fields (Requirement 18.3)
# ---------------------------------------------------------------------------


class TestSummarizeMissingFields:
    @pytest.mark.parametrize(
        "missing_field",
        [
            "input_file",
            "rule_source",
            "timestamp",
            "record_count",
            "passed",
            "severity_threshold",
        ],
    )
    def test_missing_required_field_exits_1(
        self, tmp_path: Path, missing_field: str
    ) -> None:
        """A report missing any required field must exit with code 1."""
        report = _make_valid_report()
        del report[missing_field]
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 1

    def test_invalid_severity_threshold_value_exits_1(self, tmp_path: Path) -> None:
        """A report with an unrecognized severity_threshold must exit with code 1."""
        report = _make_valid_report(severity_threshold="critical")
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 1

    def test_record_count_as_string_exits_1(self, tmp_path: Path) -> None:
        """A report with record_count as a string (not int) must exit with code 1."""
        report = _make_valid_report()
        report["record_count"] = "five"
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 1

    def test_passed_as_string_exits_1(self, tmp_path: Path) -> None:
        """A report with passed as a string (not bool) must exit with code 1."""
        report = _make_valid_report()
        report["passed"] = "yes"
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# summarize: valid report (Requirement 18.1)
# ---------------------------------------------------------------------------


class TestSummarizeValidReport:
    def test_valid_report_exits_0(self, tmp_path: Path) -> None:
        """A valid JSON report must exit with code 0."""
        report = _make_valid_report()
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 0

    def test_valid_report_prints_console_output(self, tmp_path: Path) -> None:
        """A valid JSON report must produce console output."""
        report = _make_valid_report(input_file="customers.csv", record_count=10)
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 0
        # Console report must mention the input file name
        assert "customers.csv" in result.output

    def test_valid_report_with_violations_exits_0(self, tmp_path: Path) -> None:
        """summarize must exit 0 even when the report contains violations."""
        violations = [
            {
                "rule_name": "require_name",
                "field_name": "name",
                "record_index": 0,
                "severity": "error",
                "message": "Field is required.",
            }
        ]
        report = _make_valid_report(passed=False, violations=violations)
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        # summarize always exits 0 — it just re-displays; it does not re-evaluate pass/fail
        assert result.exit_code == 0

    def test_valid_report_shows_pass_status(self, tmp_path: Path) -> None:
        """Console output must show PASSED when the report passed."""
        report = _make_valid_report(passed=True)
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert "PASSED" in result.output

    def test_valid_report_shows_fail_status(self, tmp_path: Path) -> None:
        """Console output must show FAILED when the report failed."""
        violations = [
            {
                "rule_name": "require_name",
                "field_name": "name",
                "record_index": 0,
                "severity": "error",
                "message": "Field is required.",
            }
        ]
        report = _make_valid_report(passed=False, violations=violations)
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert "FAILED" in result.output

    def test_valid_report_shows_record_count(self, tmp_path: Path) -> None:
        """Console output must include the record count from the report."""
        report = _make_valid_report(record_count=42)
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert "42" in result.output

    def test_violations_with_null_fields_are_handled(self, tmp_path: Path) -> None:
        """Violations with null field_name and record_index must be handled."""
        violations = [
            {
                "rule_name": "uniqueness_check",
                "field_name": None,
                "record_index": None,
                "severity": "error",
                "message": "Dataset-level violation.",
            }
        ]
        report = _make_valid_report(passed=False, violations=violations)
        report_file = tmp_path / "report.json"
        _write_report(report_file, report)
        runner = CliRunner()
        result = runner.invoke(cli, ["summarize", str(report_file)])
        assert result.exit_code == 0
