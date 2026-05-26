"""
Integration tests for the CLI ``validate`` command.

Tests cover:
- Basic invocation with CSV and JSON inputs
- Rule source options (YAML and JSON rules files)
- Exit codes (0 for pass, 1 for failures)
- Output directory flag (--output-dir) — JSON and Markdown reports written
- Severity threshold flag (--severity-threshold) behaviour
- Error cases: missing files, invalid inputs, missing required CLI args

Requirements: 17.1, 17.2, 17.3, 17.4, 17.5, 17.6
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from policy_dq.cli import cli


# ---------------------------------------------------------------------------
# Helpers — inline fixture writers
# ---------------------------------------------------------------------------


def _write(path: Path, content: str) -> Path:
    """Write *content* to *path* (UTF-8) and return the path."""
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Fixtures — data files
# ---------------------------------------------------------------------------


@pytest.fixture()
def runner() -> CliRunner:
    """Return a Click test runner (stderr mixed into stdout by default in Click 8.2+)."""
    return CliRunner()


@pytest.fixture()
def clean_csv(tmp_path: Path) -> Path:
    """A CSV file with no violations — all records are valid."""
    content = (
        "id,name,email,age\n"
        "1,Alice,alice@example.com,30\n"
        "2,Bob,bob@example.com,25\n"
        "3,Carol,carol@example.com,40\n"
    )
    return _write(tmp_path / "clean.csv", content)


@pytest.fixture()
def dirty_csv(tmp_path: Path) -> Path:
    """A CSV file with known violations (missing name, bad email, duplicate id)."""
    content = (
        "id,name,email,age\n"
        "1,Alice,alice@example.com,30\n"
        "2,,not-an-email,25\n"
        "1,Carol,carol@example.com,40\n"
    )
    return _write(tmp_path / "dirty.csv", content)


@pytest.fixture()
def clean_json(tmp_path: Path) -> Path:
    """A JSON array file with no violations."""
    data = [
        {"id": "A1", "name": "Widget Alpha", "price": 10.0},
        {"id": "A2", "name": "Widget Beta", "price": 20.0},
    ]
    return _write(tmp_path / "clean.json", json.dumps(data))


@pytest.fixture()
def dirty_json(tmp_path: Path) -> Path:
    """A JSON array file with known violations (missing name, negative price)."""
    data = [
        {"id": "A1", "name": "Widget Alpha", "price": 10.0},
        {"id": "A2", "name": "", "price": -5.0},
    ]
    return _write(tmp_path / "dirty.json", json.dumps(data))


# ---------------------------------------------------------------------------
# Fixtures — rules files
# ---------------------------------------------------------------------------


@pytest.fixture()
def passing_yaml_rules(tmp_path: Path) -> Path:
    """YAML rules that produce zero violations against clean_csv."""
    content = (
        "- name: require_name\n"
        "  type: required_field\n"
        "  field: name\n"
        "  severity: error\n"
        "- name: require_email\n"
        "  type: required_field\n"
        "  field: email\n"
        "  severity: error\n"
    )
    return _write(tmp_path / "passing_rules.yaml", content)


@pytest.fixture()
def failing_yaml_rules(tmp_path: Path) -> Path:
    """YAML rules that produce error violations against dirty_csv."""
    content = (
        "- name: require_name\n"
        "  type: required_field\n"
        "  field: name\n"
        "  severity: error\n"
        "- name: email_format\n"
        "  type: regex\n"
        "  field: email\n"
        "  pattern: '^[^@]+@[^@]+\\.[^@]+$'\n"
        "  severity: error\n"
        "- name: unique_id\n"
        "  type: uniqueness\n"
        "  field: id\n"
        "  severity: error\n"
    )
    return _write(tmp_path / "failing_rules.yaml", content)


@pytest.fixture()
def warning_only_yaml_rules(tmp_path: Path) -> Path:
    """YAML rules that produce only warning violations against dirty_csv."""
    content = (
        "- name: require_name\n"
        "  type: required_field\n"
        "  field: name\n"
        "  severity: warning\n"
        "- name: email_format\n"
        "  type: regex\n"
        "  field: email\n"
        "  pattern: '^[^@]+@[^@]+\\.[^@]+$'\n"
        "  severity: warning\n"
    )
    return _write(tmp_path / "warning_rules.yaml", content)


@pytest.fixture()
def info_only_yaml_rules(tmp_path: Path) -> Path:
    """YAML rules that produce only info violations against dirty_csv."""
    content = (
        "- name: require_name\n"
        "  type: required_field\n"
        "  field: name\n"
        "  severity: info\n"
    )
    return _write(tmp_path / "info_rules.yaml", content)


@pytest.fixture()
def passing_json_rules(tmp_path: Path) -> Path:
    """JSON rules that produce zero violations against clean_json."""
    rules = [
        {"name": "require_name", "type": "required_field",
         "field": "name", "severity": "error"},
        {"name": "price_range", "type": "numeric_range",
         "field": "price", "min": 0, "max": 10000, "severity": "error"},
    ]
    return _write(tmp_path / "passing_rules.json", json.dumps(rules))


@pytest.fixture()
def failing_json_rules(tmp_path: Path) -> Path:
    """JSON rules that produce error violations against dirty_json."""
    rules = [
        {"name": "require_name", "type": "required_field",
         "field": "name", "severity": "error"},
        {"name": "price_range", "type": "numeric_range",
         "field": "price", "min": 0, "max": 10000, "severity": "error"},
    ]
    return _write(tmp_path / "failing_rules.json", json.dumps(rules))


# ---------------------------------------------------------------------------
# 1. Basic invocation — CSV input with YAML rules
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_csv_with_yaml_rules_exits_zero_on_pass(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """validate with a clean CSV and passing YAML rules exits with code 0."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_validate_csv_with_yaml_rules_exits_one_on_fail(
    runner: CliRunner, dirty_csv: Path, failing_yaml_rules: Path
) -> None:
    """validate with a dirty CSV and failing YAML rules exits with code 1."""
    result = runner.invoke(
        cli,
        ["validate", str(dirty_csv), "--rules", str(failing_yaml_rules)],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_csv_produces_console_output(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """validate always prints a console summary to stdout."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output
    assert result.output.strip() != ""


@pytest.mark.integration
def test_validate_csv_output_contains_input_filename(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """Console output includes the input file name."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output
    assert "clean.csv" in result.output


@pytest.mark.integration
def test_validate_csv_output_contains_passed_status(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """Console output shows PASSED when validation passes."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output
    assert "PASSED" in result.output


@pytest.mark.integration
def test_validate_csv_output_contains_failed_status(
    runner: CliRunner, dirty_csv: Path, failing_yaml_rules: Path
) -> None:
    """Console output shows FAILED when validation fails."""
    result = runner.invoke(
        cli,
        ["validate", str(dirty_csv), "--rules", str(failing_yaml_rules)],
    )
    assert result.exit_code == 1
    assert "FAILED" in result.output


# ---------------------------------------------------------------------------
# 2. Basic invocation — JSON input with JSON rules
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_json_with_json_rules_exits_zero_on_pass(
    runner: CliRunner, clean_json: Path, passing_json_rules: Path
) -> None:
    """validate with a clean JSON file and passing JSON rules exits with code 0."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_json), "--rules", str(passing_json_rules)],
    )
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_validate_json_with_json_rules_exits_one_on_fail(
    runner: CliRunner, dirty_json: Path, failing_json_rules: Path
) -> None:
    """validate with a dirty JSON file and failing JSON rules exits with code 1."""
    result = runner.invoke(
        cli,
        ["validate", str(dirty_json), "--rules", str(failing_json_rules)],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_json_output_contains_input_filename(
    runner: CliRunner, clean_json: Path, passing_json_rules: Path
) -> None:
    """Console output includes the JSON input file name."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_json), "--rules", str(passing_json_rules)],
    )
    assert result.exit_code == 0, result.output
    assert "clean.json" in result.output


# ---------------------------------------------------------------------------
# 3. CSV input with JSON rules (cross-format)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_csv_with_json_rules_exits_zero_on_pass(
    runner: CliRunner, clean_csv: Path, tmp_path: Path
) -> None:
    """validate accepts a CSV input file with a JSON rules file."""
    rules = [
        {"name": "require_name", "type": "required_field",
         "field": "name", "severity": "error"},
    ]
    json_rules = _write(tmp_path / "rules.json", json.dumps(rules))
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(json_rules)],
    )
    assert result.exit_code == 0, result.output


# ---------------------------------------------------------------------------
# 4. --output-dir flag — report files written
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_output_dir_creates_json_report(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path, tmp_path: Path
) -> None:
    """--output-dir causes a JSON report file to be written."""
    output_dir = tmp_path / "reports"
    result = runner.invoke(
        cli,
        [
            "validate", str(clean_csv),
            "--rules", str(passing_yaml_rules),
            "--output-dir", str(output_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    json_files = list(output_dir.glob("*.json"))
    assert len(json_files) == 1


@pytest.mark.integration
def test_validate_output_dir_creates_markdown_report(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path, tmp_path: Path
) -> None:
    """--output-dir causes a Markdown report file to be written."""
    output_dir = tmp_path / "reports"
    result = runner.invoke(
        cli,
        [
            "validate", str(clean_csv),
            "--rules", str(passing_yaml_rules),
            "--output-dir", str(output_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    md_files = list(output_dir.glob("*.md"))
    assert len(md_files) == 1


@pytest.mark.integration
def test_validate_output_dir_json_report_is_valid(
    runner: CliRunner, dirty_csv: Path, failing_yaml_rules: Path, tmp_path: Path
) -> None:
    """The JSON report written by --output-dir is valid, parseable JSON."""
    output_dir = tmp_path / "reports"
    result = runner.invoke(
        cli,
        [
            "validate", str(dirty_csv),
            "--rules", str(failing_yaml_rules),
            "--output-dir", str(output_dir),
        ],
    )
    assert result.exit_code == 1  # dirty data → fail
    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)


@pytest.mark.integration
def test_validate_output_dir_json_report_contains_required_fields(
    runner: CliRunner, dirty_csv: Path, failing_yaml_rules: Path, tmp_path: Path
) -> None:
    """The JSON report contains all required top-level fields."""
    output_dir = tmp_path / "reports"
    runner.invoke(
        cli,
        [
            "validate", str(dirty_csv),
            "--rules", str(failing_yaml_rules),
            "--output-dir", str(output_dir),
        ],
    )
    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    required_keys = {
        "input_file", "rule_source", "timestamp", "record_count",
        "passed", "severity_threshold", "summary", "violations",
    }
    assert required_keys.issubset(parsed.keys())


@pytest.mark.integration
def test_validate_output_dir_json_report_passed_false_on_fail(
    runner: CliRunner, dirty_csv: Path, failing_yaml_rules: Path, tmp_path: Path
) -> None:
    """The JSON report's 'passed' field is False when validation fails."""
    output_dir = tmp_path / "reports"
    runner.invoke(
        cli,
        [
            "validate", str(dirty_csv),
            "--rules", str(failing_yaml_rules),
            "--output-dir", str(output_dir),
        ],
    )
    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    assert parsed["passed"] is False


@pytest.mark.integration
def test_validate_output_dir_json_report_passed_true_on_pass(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path, tmp_path: Path
) -> None:
    """The JSON report's 'passed' field is True when validation passes."""
    output_dir = tmp_path / "reports"
    runner.invoke(
        cli,
        [
            "validate", str(clean_csv),
            "--rules", str(passing_yaml_rules),
            "--output-dir", str(output_dir),
        ],
    )
    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    assert parsed["passed"] is True


@pytest.mark.integration
def test_validate_no_output_dir_writes_no_files(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path, tmp_path: Path
) -> None:
    """Without --output-dir, no report files are written."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output
    # tmp_path should have only the fixture files, no report subdirectory
    report_dirs = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert len(report_dirs) == 0


# ---------------------------------------------------------------------------
# 5. --severity-threshold flag behaviour
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_severity_threshold_error_passes_on_warnings_only(
    runner: CliRunner, dirty_csv: Path, warning_only_yaml_rules: Path
) -> None:
    """With --severity-threshold error, warning violations do not cause failure."""
    result = runner.invoke(
        cli,
        [
            "validate", str(dirty_csv),
            "--rules", str(warning_only_yaml_rules),
            "--severity-threshold", "error",
        ],
    )
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_validate_severity_threshold_warning_fails_on_warnings(
    runner: CliRunner, dirty_csv: Path, warning_only_yaml_rules: Path
) -> None:
    """With --severity-threshold warning, warning violations cause failure (exit 1)."""
    result = runner.invoke(
        cli,
        [
            "validate", str(dirty_csv),
            "--rules", str(warning_only_yaml_rules),
            "--severity-threshold", "warning",
        ],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_severity_threshold_info_fails_on_info(
    runner: CliRunner, dirty_csv: Path, info_only_yaml_rules: Path
) -> None:
    """With --severity-threshold info, info violations cause failure (exit 1)."""
    result = runner.invoke(
        cli,
        [
            "validate", str(dirty_csv),
            "--rules", str(info_only_yaml_rules),
            "--severity-threshold", "info",
        ],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_severity_threshold_info_passes_on_clean_data(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """With --severity-threshold info, clean data still exits with code 0."""
    result = runner.invoke(
        cli,
        [
            "validate", str(clean_csv),
            "--rules", str(passing_yaml_rules),
            "--severity-threshold", "info",
        ],
    )
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_validate_default_severity_threshold_is_error(
    runner: CliRunner, dirty_csv: Path, warning_only_yaml_rules: Path
) -> None:
    """Without --severity-threshold, the default is 'error' (warnings don't fail)."""
    result = runner.invoke(
        cli,
        ["validate", str(dirty_csv), "--rules", str(warning_only_yaml_rules)],
    )
    # Only warning violations → default threshold=error → should pass
    assert result.exit_code == 0, result.output


@pytest.mark.integration
def test_validate_severity_threshold_stored_in_json_report(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path, tmp_path: Path
) -> None:
    """The JSON report records the severity threshold that was used."""
    output_dir = tmp_path / "reports"
    runner.invoke(
        cli,
        [
            "validate", str(clean_csv),
            "--rules", str(passing_yaml_rules),
            "--output-dir", str(output_dir),
            "--severity-threshold", "warning",
        ],
    )
    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    assert parsed["severity_threshold"] == "warning"


@pytest.mark.integration
def test_validate_invalid_severity_threshold_exits_nonzero(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """An unrecognized --severity-threshold value causes a usage error (non-zero exit)."""
    result = runner.invoke(
        cli,
        [
            "validate", str(clean_csv),
            "--rules", str(passing_yaml_rules),
            "--severity-threshold", "critical",
        ],
    )
    assert result.exit_code != 0


# ---------------------------------------------------------------------------
# 6. Error cases — missing or invalid input files
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_missing_input_file_exits_one(
    runner: CliRunner, passing_yaml_rules: Path
) -> None:
    """A non-existent input file produces exit code 1."""
    result = runner.invoke(
        cli,
        ["validate", "/no/such/file.csv", "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_missing_input_file_prints_error(
    runner: CliRunner, passing_yaml_rules: Path
) -> None:
    """A non-existent input file prints a descriptive error message."""
    result = runner.invoke(
        cli,
        ["validate", "/no/such/file.csv", "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 1
    assert result.output.strip() != ""


@pytest.mark.integration
def test_validate_missing_rules_file_exits_one(
    runner: CliRunner, clean_csv: Path
) -> None:
    """A non-existent rules file produces exit code 1."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", "/no/such/rules.yaml"],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_missing_rules_file_prints_error(
    runner: CliRunner, clean_csv: Path
) -> None:
    """A non-existent rules file prints a descriptive error message."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", "/no/such/rules.yaml"],
    )
    assert result.exit_code == 1
    assert result.output.strip() != ""


@pytest.mark.integration
def test_validate_invalid_json_input_exits_one(
    runner: CliRunner, tmp_path: Path, passing_json_rules: Path
) -> None:
    """A JSON input file with invalid syntax produces exit code 1."""
    bad_json = _write(tmp_path / "bad.json", "{not valid json")
    result = runner.invoke(
        cli,
        ["validate", str(bad_json), "--rules", str(passing_json_rules)],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_invalid_yaml_rules_exits_one(
    runner: CliRunner, clean_csv: Path, tmp_path: Path
) -> None:
    """A YAML rules file with invalid syntax produces exit code 1."""
    bad_yaml = _write(tmp_path / "bad_rules.yaml", "- name: [unclosed bracket")
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(bad_yaml)],
    )
    assert result.exit_code == 1


@pytest.mark.integration
def test_validate_invalid_json_rules_exits_one(
    runner: CliRunner, clean_csv: Path, tmp_path: Path
) -> None:
    """A JSON rules file with invalid syntax produces exit code 1."""
    bad_json_rules = _write(tmp_path / "bad_rules.json", "[{not valid")
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(bad_json_rules)],
    )
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# 7. Error cases — missing required CLI arguments
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_missing_input_file_arg_exits_nonzero(
    runner: CliRunner, passing_yaml_rules: Path
) -> None:
    """Omitting the <input-file> positional argument produces a usage error."""
    result = runner.invoke(
        cli,
        ["validate", "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code != 0


@pytest.mark.integration
def test_validate_missing_rules_option_exits_nonzero(
    runner: CliRunner, clean_csv: Path
) -> None:
    """Omitting the required --rules option produces a usage error."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv)],
    )
    assert result.exit_code != 0


@pytest.mark.integration
def test_validate_no_args_exits_nonzero(runner: CliRunner) -> None:
    """Invoking validate with no arguments at all produces a usage error."""
    result = runner.invoke(cli, ["validate"])
    assert result.exit_code != 0


# ---------------------------------------------------------------------------
# 8. Console output content — violations listed
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_validate_console_output_lists_violations(
    runner: CliRunner, dirty_csv: Path, failing_yaml_rules: Path
) -> None:
    """Console output lists individual violations when they exist."""
    result = runner.invoke(
        cli,
        ["validate", str(dirty_csv), "--rules", str(failing_yaml_rules)],
    )
    assert result.exit_code == 1
    # At least one rule name should appear in the output
    assert any(
        name in result.output
        for name in ("require_name", "email_format", "unique_id")
    )


@pytest.mark.integration
def test_validate_console_output_all_records_passed_message(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """Console output prints 'All records passed' when there are no violations."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output
    assert "All records passed" in result.output


@pytest.mark.integration
def test_validate_console_output_contains_record_count(
    runner: CliRunner, clean_csv: Path, passing_yaml_rules: Path
) -> None:
    """Console output includes the total record count."""
    result = runner.invoke(
        cli,
        ["validate", str(clean_csv), "--rules", str(passing_yaml_rules)],
    )
    assert result.exit_code == 0, result.output
    # clean_csv has 3 data rows
    assert "3" in result.output
