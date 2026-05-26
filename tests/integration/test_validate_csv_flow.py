"""
Integration tests for the full CSV validation pipeline.

Covers: CSV input → YAML rules → validate → all three reports generated.

The pipeline under test:
    load_data(csv_file) → Dataset
    load_rules(yaml_file) → list[Rule]
    validate(dataset, rules) → ValidationResult
    generate_reports(result, output_dir) → JSON + Markdown files written
    print_console_report(result) → console output

Requirements: 1.1, 3.1, 14.1, 15.1, 16.1
"""

from __future__ import annotations

import json
import re
from io import StringIO
from pathlib import Path

import pytest

import policy_dq
from policy_dq import generate_reports, load_data, load_rules, validate
from policy_dq.models import Dataset, ParseError, RuleLoadError, Severity
from policy_dq.reporters.console import print_console_report


# ---------------------------------------------------------------------------
# Helpers — inline fixture writers
# ---------------------------------------------------------------------------


def _write_csv(path: Path, content: str) -> Path:
    """Write *content* to *path* (UTF-8) and return the path."""
    path.write_text(content, encoding="utf-8")
    return path


def _write_yaml(path: Path, content: str) -> Path:
    """Write *content* to *path* (UTF-8) and return the path."""
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def employees_csv(tmp_path: Path) -> Path:
    """A CSV file with realistic employee data containing known violations."""
    content = (
        "id,name,email,age,department,salary,start_date,status\n"
        "1,Alice Johnson,alice.johnson@acme.com,34,Engineering,95000,2019-03-15,active\n"
        "2,Bob Smith,bob.smith@acme.com,28,Marketing,62000,2021-07-01,active\n"
        "3,Carol White,carol.white@acme.com,45,Engineering,112000,2015-11-20,active\n"
        "4,David Lee,not-an-email,29,Sales,58000,2022-01-10,active\n"
        "5,Eve Martinez,eve.martinez@acme.com,-5,HR,54000,2020-06-30,active\n"
        "6,Frank Brown,frank.brown@acme.com,52,Finance,88000,2010-04-05,inactive\n"
        "7,,ghost@acme.com,31,Engineering,75000,2023-02-14,active\n"
        "8,Hannah Kim,hannah.kim@acme.com,27,Marketing,61000,2021-07-01,active\n"
        "1,Ivan Petrov,ivan.petrov@acme.com,38,Engineering,99000,2018-09-01,active\n"
        "10,Jane Doe,jane.doe@acme.com,999,Sales,,2023-08-22,active\n"
        "11,Karl Müller,karl@acme.com,41,Finance,102000,not-a-date,active\n"
        "12,Laura Chen,laura.chen@acme.com,33,HR,57000,2022-05-17,\n"
    )
    return _write_csv(tmp_path / "employees.csv", content)


@pytest.fixture()
def clean_csv(tmp_path: Path) -> Path:
    """A CSV file with no violations — all records are valid."""
    content = (
        "id,name,email,age,start_date\n"
        "1,Alice,alice@example.com,30,2020-01-01\n"
        "2,Bob,bob@example.com,25,2021-06-15\n"
        "3,Carol,carol@example.com,40,2019-03-10\n"
    )
    return _write_csv(tmp_path / "clean.csv", content)


@pytest.fixture()
def empty_csv(tmp_path: Path) -> Path:
    """A CSV file with a header row but no data rows."""
    content = "id,name,email\n"
    return _write_csv(tmp_path / "empty.csv", content)


@pytest.fixture()
def required_field_rules_yaml(tmp_path: Path) -> Path:
    """YAML rules file: required-field checks on 'name' and 'email'."""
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
    return _write_yaml(tmp_path / "required_rules.yaml", content)


@pytest.fixture()
def all_rule_types_yaml(tmp_path: Path) -> Path:
    """YAML rules file covering all six rule types against the employees CSV."""
    content = (
        "- name: require_name\n"
        "  type: required_field\n"
        "  field: name\n"
        "  severity: error\n"
        "\n"
        "- name: require_salary\n"
        "  type: required_field\n"
        "  field: salary\n"
        "  severity: warning\n"
        "\n"
        "- name: require_status\n"
        "  type: required_field\n"
        "  field: status\n"
        "  severity: info\n"
        "\n"
        "- name: age_type_check\n"
        "  type: type_check\n"
        "  field: age\n"
        "  expected_type: integer\n"
        "  severity: error\n"
        "\n"
        "- name: email_format\n"
        "  type: regex\n"
        "  field: email\n"
        "  pattern: '^[^@]+@[^@]+\\.[^@]+$'\n"
        "  severity: error\n"
        "\n"
        "- name: age_range\n"
        "  type: numeric_range\n"
        "  field: age\n"
        "  min: 0\n"
        "  max: 120\n"
        "  severity: error\n"
        "\n"
        "- name: unique_id\n"
        "  type: uniqueness\n"
        "  field: id\n"
        "  severity: error\n"
        "\n"
        "- name: start_date_type\n"
        "  type: type_check\n"
        "  field: start_date\n"
        "  expected_type: date\n"
        "  severity: warning\n"
    )
    return _write_yaml(tmp_path / "all_rules.yaml", content)


@pytest.fixture()
def clean_rules_yaml(tmp_path: Path) -> Path:
    """YAML rules file that will produce zero violations against clean_csv."""
    content = (
        "- name: require_name\n"
        "  type: required_field\n"
        "  field: name\n"
        "  severity: error\n"
        "- name: require_email\n"
        "  type: required_field\n"
        "  field: email\n"
        "  severity: error\n"
        "- name: age_range\n"
        "  type: numeric_range\n"
        "  field: age\n"
        "  min: 0\n"
        "  max: 150\n"
        "  severity: error\n"
        "- name: unique_id\n"
        "  type: uniqueness\n"
        "  field: id\n"
        "  severity: error\n"
    )
    return _write_yaml(tmp_path / "clean_rules.yaml", content)


# ---------------------------------------------------------------------------
# 1. Data parsing — load_data with CSV
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_load_csv_returns_dataset(employees_csv: Path) -> None:
    """load_data on a valid CSV returns a Dataset (not a ParseError)."""
    result = load_data(str(employees_csv))
    assert isinstance(result, Dataset)


@pytest.mark.integration
def test_load_csv_record_count(employees_csv: Path) -> None:
    """Dataset has the expected number of records (12 data rows)."""
    dataset = load_data(str(employees_csv))
    assert isinstance(dataset, Dataset)
    assert dataset.record_count == 12


@pytest.mark.integration
def test_load_csv_source_file_stored(employees_csv: Path) -> None:
    """Dataset.source_file matches the path that was loaded."""
    dataset = load_data(str(employees_csv))
    assert isinstance(dataset, Dataset)
    assert dataset.source_file == str(employees_csv)


@pytest.mark.integration
def test_load_csv_field_names_from_header(employees_csv: Path) -> None:
    """Field names on each record come from the CSV header row."""
    dataset = load_data(str(employees_csv))
    assert isinstance(dataset, Dataset)
    first = dataset.records[0]
    assert "id" in first.fields
    assert "name" in first.fields
    assert "email" in first.fields
    assert "age" in first.fields


@pytest.mark.integration
def test_load_csv_field_values(employees_csv: Path) -> None:
    """First record has the expected field values."""
    dataset = load_data(str(employees_csv))
    assert isinstance(dataset, Dataset)
    first = dataset.records[0]
    assert first.fields["name"] == "Alice Johnson"
    assert first.fields["email"] == "alice.johnson@acme.com"


@pytest.mark.integration
def test_load_csv_empty_file_returns_empty_dataset(empty_csv: Path) -> None:
    """A header-only CSV returns a Dataset with zero records."""
    result = load_data(str(empty_csv))
    assert isinstance(result, Dataset)
    assert result.record_count == 0


@pytest.mark.integration
def test_load_csv_missing_file_returns_parse_error(tmp_path: Path) -> None:
    """A non-existent CSV path returns a ParseError, not a Dataset."""
    result = load_data(str(tmp_path / "nonexistent.csv"))
    assert isinstance(result, ParseError)


@pytest.mark.integration
def test_load_csv_parse_error_contains_file_path(tmp_path: Path) -> None:
    """ParseError.file_path identifies the missing file."""
    missing = str(tmp_path / "missing.csv")
    result = load_data(missing)
    assert isinstance(result, ParseError)
    assert "missing.csv" in result.file_path or "missing.csv" in result.message


# ---------------------------------------------------------------------------
# 2. Rule loading — load_rules from YAML
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_load_yaml_rules_returns_list(required_field_rules_yaml: Path) -> None:
    """load_rules on a valid YAML file returns a list of Rule objects."""
    result = load_rules(str(required_field_rules_yaml))
    assert isinstance(result, list)
    assert len(result) == 2


@pytest.mark.integration
def test_load_yaml_rules_names(required_field_rules_yaml: Path) -> None:
    """Loaded rules have the names defined in the YAML file."""
    rules = load_rules(str(required_field_rules_yaml))
    assert isinstance(rules, list)
    names = [r.name for r in rules]
    assert "require_name" in names
    assert "require_email" in names


@pytest.mark.integration
def test_load_yaml_rules_severity(required_field_rules_yaml: Path) -> None:
    """Loaded rules carry the severity specified in the YAML file."""
    rules = load_rules(str(required_field_rules_yaml))
    assert isinstance(rules, list)
    for rule in rules:
        assert rule.severity == Severity.ERROR


@pytest.mark.integration
def test_load_yaml_rules_all_types(all_rule_types_yaml: Path) -> None:
    """All six rule types load successfully from a single YAML file."""
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(rules, list)
    rule_types = {r.type.value for r in rules}
    assert "required_field" in rule_types
    assert "type_check" in rule_types
    assert "regex" in rule_types
    assert "numeric_range" in rule_types
    assert "uniqueness" in rule_types


@pytest.mark.integration
def test_load_yaml_rules_missing_file_returns_error(tmp_path: Path) -> None:
    """A non-existent YAML path returns a RuleLoadError."""
    result = load_rules(str(tmp_path / "nonexistent.yaml"))
    assert isinstance(result, RuleLoadError)


# ---------------------------------------------------------------------------
# 3. Full pipeline — validate produces a ValidationResult
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_full_pipeline_returns_validation_result(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """The full pipeline (load_data → load_rules → validate) returns a ValidationResult."""
    from policy_dq.models import ValidationResult

    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert isinstance(result, ValidationResult)


@pytest.mark.integration
def test_full_pipeline_detects_violations(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """Validation of the employees CSV with all-rule-types YAML produces violations."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert len(result.violations) > 0


@pytest.mark.integration
def test_full_pipeline_result_is_failed(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """Validation result is marked failed when error-severity violations exist."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert result.passed is False


@pytest.mark.integration
def test_full_pipeline_record_count_matches_dataset(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """ValidationResult.record_count equals the number of records in the dataset."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert result.record_count == dataset.record_count


@pytest.mark.integration
def test_full_pipeline_input_file_stored(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """ValidationResult.input_file matches the CSV path."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert result.input_file == str(employees_csv)


@pytest.mark.integration
def test_full_pipeline_rule_source_stored(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """ValidationResult.rule_source matches the YAML path passed to validate."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert result.rule_source == str(all_rule_types_yaml)


@pytest.mark.integration
def test_full_pipeline_clean_data_passes(
    clean_csv: Path, clean_rules_yaml: Path
) -> None:
    """Validation of clean data with matching rules produces zero violations and passes."""
    dataset = load_data(str(clean_csv))
    rules = load_rules(str(clean_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_yaml))
    assert result.passed is True
    assert len(result.violations) == 0


@pytest.mark.integration
def test_full_pipeline_empty_dataset_no_violations(
    empty_csv: Path, required_field_rules_yaml: Path
) -> None:
    """An empty dataset produces no violations (no records to check)."""
    dataset = load_data(str(empty_csv))
    rules = load_rules(str(required_field_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(required_field_rules_yaml))
    assert result.record_count == 0
    assert len(result.violations) == 0
    assert result.passed is True


# ---------------------------------------------------------------------------
# 4. Specific violation detection
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_required_field_violation_detected(
    employees_csv: Path, required_field_rules_yaml: Path
) -> None:
    """Missing 'name' on row 7 (index 6) produces a required_field violation."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(required_field_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(required_field_rules_yaml))
    name_violations = [
        v for v in result.violations if v.rule_name == "require_name"
    ]
    assert len(name_violations) >= 1
    # Row 7 (0-based index 6) has an empty name
    assert any(v.record_index == 6 for v in name_violations)


@pytest.mark.integration
def test_email_regex_violation_detected(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """'not-an-email' on row 4 (index 3) triggers the email_format regex rule."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    email_violations = [
        v for v in result.violations if v.rule_name == "email_format"
    ]
    assert any(v.record_index == 3 for v in email_violations)


@pytest.mark.integration
def test_numeric_range_violation_detected(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """Age -5 on row 5 (index 4) and age 999 on row 10 (index 9) trigger age_range."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    age_violations = [
        v for v in result.violations if v.rule_name == "age_range"
    ]
    record_indices = {v.record_index for v in age_violations}
    assert 4 in record_indices  # age = -5
    assert 9 in record_indices  # age = 999


@pytest.mark.integration
def test_uniqueness_violation_detected(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """Duplicate id=1 on rows 1 and 9 (indices 0 and 8) triggers unique_id."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    uniqueness_violations = [
        v for v in result.violations if v.rule_name == "unique_id"
    ]
    assert len(uniqueness_violations) >= 2
    record_indices = {v.record_index for v in uniqueness_violations}
    assert 0 in record_indices
    assert 8 in record_indices


@pytest.mark.integration
def test_violation_severity_matches_rule(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """Every violation's severity equals the severity of the rule that generated it."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    rule_severity = {r.name: r.severity for r in rules}
    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))

    for violation in result.violations:
        expected = rule_severity[violation.rule_name]
        assert violation.severity == expected, (
            f"Violation from rule '{violation.rule_name}' has severity "
            f"'{violation.severity}' but rule severity is '{expected}'"
        )


@pytest.mark.integration
def test_violation_summary_counts_consistent(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """summary.error_count + warning_count + info_count == len(violations)."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    s = result.summary
    assert s.error_count + s.warning_count + s.info_count == len(result.violations)


# ---------------------------------------------------------------------------
# 5. Severity threshold behaviour
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_severity_threshold_warning_fails_on_warnings(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """With threshold=warning, result fails when warning violations exist."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(
        dataset, rules,
        severity_threshold=Severity.WARNING,
        rule_source=str(all_rule_types_yaml),
    )
    # employees CSV has salary missing (warning) and start_date issues (warning)
    assert result.passed is False


@pytest.mark.integration
def test_severity_threshold_info_fails_on_info(
    employees_csv: Path, all_rule_types_yaml: Path
) -> None:
    """With threshold=info, result fails when any violation exists."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(
        dataset, rules,
        severity_threshold=Severity.INFO,
        rule_source=str(all_rule_types_yaml),
    )
    assert result.passed is False


@pytest.mark.integration
def test_severity_threshold_stored_in_result(
    employees_csv: Path, required_field_rules_yaml: Path
) -> None:
    """The severity_threshold used is stored in the ValidationResult."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(required_field_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(
        dataset, rules,
        severity_threshold=Severity.WARNING,
        rule_source=str(required_field_rules_yaml),
    )
    assert result.severity_threshold == Severity.WARNING


# ---------------------------------------------------------------------------
# 6. Report generation — JSON report
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_generate_reports_creates_json_file(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """generate_reports writes a JSON report file to the output directory."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_files = list(output_dir.glob("*.json"))
    assert len(json_files) == 1


@pytest.mark.integration
def test_json_report_filename_pattern(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """JSON report filename follows the pattern {input_filename}_report_{timestamp}.json."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_files = list(output_dir.glob("*.json"))
    assert len(json_files) == 1
    filename = json_files[0].name
    assert filename.startswith("employees_report_")
    assert filename.endswith(".json")


@pytest.mark.integration
def test_json_report_is_valid_json(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """The JSON report file contains valid, parseable JSON."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)


@pytest.mark.integration
def test_json_report_contains_required_fields(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """JSON report contains all required top-level fields from the design schema."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))

    required_keys = {
        "input_file", "rule_source", "timestamp", "record_count",
        "passed", "severity_threshold", "summary", "violations",
    }
    assert required_keys.issubset(parsed.keys())


@pytest.mark.integration
def test_json_report_violations_list(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """JSON report violations list matches the ValidationResult violations."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))

    assert len(parsed["violations"]) == len(result.violations)
    assert parsed["record_count"] == result.record_count
    assert parsed["passed"] == result.passed


# ---------------------------------------------------------------------------
# 7. Report generation — Markdown report
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_generate_reports_creates_markdown_file(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """generate_reports writes a Markdown report file to the output directory."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_files = list(output_dir.glob("*.md"))
    assert len(md_files) == 1


@pytest.mark.integration
def test_markdown_report_filename_pattern(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """Markdown report filename follows the pattern {input_filename}_report_{timestamp}.md."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_files = list(output_dir.glob("*.md"))
    assert len(md_files) == 1
    filename = md_files[0].name
    assert filename.startswith("employees_report_")
    assert filename.endswith(".md")


@pytest.mark.integration
def test_markdown_report_contains_summary_section(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """Markdown report contains a Summary section with key metadata."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_file = next(output_dir.glob("*.md"))
    content = md_file.read_text(encoding="utf-8")

    assert "## Summary" in content
    assert "employees.csv" in content
    assert str(result.record_count) in content


@pytest.mark.integration
def test_markdown_report_contains_violations_table(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """Markdown report contains a violations table when violations exist."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert len(result.violations) > 0

    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_file = next(output_dir.glob("*.md"))
    content = md_file.read_text(encoding="utf-8")

    # Violations table header columns
    assert "Rule" in content
    assert "Field" in content
    assert "Severity" in content
    assert "Message" in content


@pytest.mark.integration
def test_markdown_report_all_passed_message(
    clean_csv: Path, clean_rules_yaml: Path, tmp_path: Path
) -> None:
    """Markdown report shows 'All records passed' when there are no violations."""
    dataset = load_data(str(clean_csv))
    rules = load_rules(str(clean_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_yaml))
    assert result.passed is True

    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_file = next(output_dir.glob("*.md"))
    content = md_file.read_text(encoding="utf-8")
    assert "All records passed" in content


# ---------------------------------------------------------------------------
# 8. Console report
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_console_report_contains_input_filename(
    employees_csv: Path, all_rule_types_yaml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report output contains the input file name."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    print_console_report(result)

    captured = capsys.readouterr()
    assert "employees.csv" in captured.out


@pytest.mark.integration
def test_console_report_contains_record_count(
    employees_csv: Path, all_rule_types_yaml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report output contains the total record count."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    print_console_report(result)

    captured = capsys.readouterr()
    assert str(result.record_count) in captured.out


@pytest.mark.integration
def test_console_report_contains_violation_count(
    employees_csv: Path, all_rule_types_yaml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report output contains the total violation count."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    print_console_report(result)

    captured = capsys.readouterr()
    assert str(len(result.violations)) in captured.out


@pytest.mark.integration
def test_console_report_shows_failed_status(
    employees_csv: Path, all_rule_types_yaml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report shows FAILED when violations exceed the threshold."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    assert result.passed is False
    print_console_report(result)

    captured = capsys.readouterr()
    assert "FAILED" in captured.out


@pytest.mark.integration
def test_console_report_shows_passed_status(
    clean_csv: Path, clean_rules_yaml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report shows PASSED when no violations exceed the threshold."""
    dataset = load_data(str(clean_csv))
    rules = load_rules(str(clean_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_yaml))
    assert result.passed is True
    print_console_report(result)

    captured = capsys.readouterr()
    assert "PASSED" in captured.out


@pytest.mark.integration
def test_console_report_all_records_passed_message(
    clean_csv: Path, clean_rules_yaml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report prints 'All records passed' when there are no violations."""
    dataset = load_data(str(clean_csv))
    rules = load_rules(str(clean_rules_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_yaml))
    print_console_report(result)

    captured = capsys.readouterr()
    assert "All records passed" in captured.out


# ---------------------------------------------------------------------------
# 9. Both report files created together
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_generate_reports_creates_both_files(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """generate_reports creates exactly one JSON and one Markdown file."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_files = list(output_dir.glob("*.json"))
    md_files = list(output_dir.glob("*.md"))
    assert len(json_files) == 1
    assert len(md_files) == 1


@pytest.mark.integration
def test_generate_reports_creates_output_dir(
    employees_csv: Path, all_rule_types_yaml: Path, tmp_path: Path
) -> None:
    """generate_reports creates the output directory if it does not exist."""
    dataset = load_data(str(employees_csv))
    rules = load_rules(str(all_rule_types_yaml))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_yaml))
    output_dir = tmp_path / "new" / "nested" / "reports"
    assert not output_dir.exists()

    generate_reports(result, str(output_dir))
    assert output_dir.exists()


# ---------------------------------------------------------------------------
# 10. Public API surface
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_public_api_functions_importable() -> None:
    """All four public API functions are importable from the policy_dq namespace."""
    assert callable(policy_dq.load_rules)
    assert callable(policy_dq.load_data)
    assert callable(policy_dq.validate)
    assert callable(policy_dq.generate_reports)


@pytest.mark.integration
def test_public_api_validate_uses_sample_employees_csv() -> None:
    """The public API works end-to-end with the sample employees.csv file."""
    import os
    from policy_dq.models import ValidationResult

    # Locate the sample file relative to the project root
    project_root = Path(__file__).parent.parent.parent
    sample_csv = project_root / "sample_data" / "employees.csv"

    if not sample_csv.exists():
        pytest.skip("sample_data/employees.csv not present")

    dataset = load_data(str(sample_csv))
    assert isinstance(dataset, Dataset)
    assert dataset.record_count > 0
