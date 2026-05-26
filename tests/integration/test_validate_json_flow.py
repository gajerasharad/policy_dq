"""
Integration tests for the full JSON validation pipeline.

Covers: JSON input → JSON rules → validate → all three reports generated.

The pipeline under test:
    load_data(json_file) → Dataset
    load_rules(json_rules_file) → list[Rule]
    validate(dataset, rules) → ValidationResult
    generate_reports(result, output_dir) → JSON + Markdown files written
    print_console_report(result) → console output

Requirements: 2.1, 4.1, 14.1, 15.1, 16.1
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import policy_dq
from policy_dq import generate_reports, load_data, load_rules, validate
from policy_dq.models import Dataset, ParseError, RuleLoadError, Severity
from policy_dq.reporters.console import print_console_report


# ---------------------------------------------------------------------------
# Helpers — inline fixture writers
# ---------------------------------------------------------------------------


def _write_json(path: Path, content: str) -> Path:
    """Write *content* to *path* (UTF-8) and return the path."""
    path.write_text(content, encoding="utf-8")
    return path


def _write_json_rules(path: Path, content: str) -> Path:
    """Write *content* to *path* (UTF-8) and return the path."""
    path.write_text(content, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Fixtures — data files
# ---------------------------------------------------------------------------


@pytest.fixture()
def products_json(tmp_path: Path) -> Path:
    """A JSON array file with realistic product data containing known violations."""
    data = [
        {"product_id": "P001", "name": "Wireless Keyboard", "price": 49.99,
         "category": "Electronics", "stock_quantity": 150,
         "sku": "WK-BLK-001", "created_date": "2023-01-15"},
        {"product_id": "P002", "name": "Ergonomic Mouse", "price": 34.95,
         "category": "Electronics", "stock_quantity": 200,
         "sku": "EM-GRY-002", "created_date": "2023-02-20"},
        {"product_id": "P003", "name": "USB-C Hub", "price": -12.00,
         "category": "Electronics", "stock_quantity": 75,
         "sku": "UC-HUB-003", "created_date": "2023-03-10"},
    ]
    return _write_json(tmp_path / "products.json", json.dumps(data))


@pytest.fixture()
def products_json_with_violations(tmp_path: Path) -> Path:
    """A JSON array with a full set of known violations across all rule types."""
    data = [
        # index 0 — valid record
        {"product_id": "P001", "name": "Wireless Keyboard", "price": 49.99,
         "category": "Electronics", "stock_quantity": 150,
         "sku": "WK-BLK-001", "created_date": "2023-01-15"},
        # index 1 — valid record
        {"product_id": "P002", "name": "Ergonomic Mouse", "price": 34.95,
         "category": "Electronics", "stock_quantity": 200,
         "sku": "EM-GRY-002", "created_date": "2023-02-20"},
        # index 2 — price below min (numeric_range violation)
        {"product_id": "P003", "name": "USB-C Hub", "price": -12.00,
         "category": "Electronics", "stock_quantity": 75,
         "sku": "UC-HUB-003", "created_date": "2023-03-10"},
        # index 3 — stock_quantity non-numeric (type_check violation)
        {"product_id": "P004", "name": "Standing Desk Mat", "price": 89.00,
         "category": "Office Furniture", "stock_quantity": "forty",
         "sku": "SD-MAT-004", "created_date": "2023-04-05"},
        # index 4 — name empty (required_field violation)
        {"product_id": "P005", "name": "", "price": 19.99,
         "category": "Accessories", "stock_quantity": 500,
         "sku": "AC-CBL-005", "created_date": "2023-05-18"},
        # index 5 — duplicate sku WK-BLK-001 (uniqueness violation)
        {"product_id": "P006", "name": "Monitor Arm", "price": 129.00,
         "category": "Office Furniture", "stock_quantity": 60,
         "sku": "WK-BLK-001", "created_date": "2023-06-22"},
        # index 6 — created_date not ISO date (type_check violation)
        {"product_id": "P007", "name": "Laptop Stand", "price": 55.50,
         "category": "Accessories", "stock_quantity": 120,
         "sku": "LS-SLV-007", "created_date": "not-a-date"},
        # index 7 — sku field absent (required_field violation)
        {"product_id": "P008", "name": "Noise-Cancelling Headphones",
         "price": 249.99, "category": "Electronics", "stock_quantity": 30,
         "created_date": "2023-08-30"},
    ]
    return _write_json(tmp_path / "products_violations.json", json.dumps(data))


@pytest.fixture()
def clean_json(tmp_path: Path) -> Path:
    """A JSON array with no violations — all records are valid."""
    data = [
        {"product_id": "A001", "name": "Widget Alpha", "price": 10.00,
         "stock_quantity": 50, "sku": "WA-001", "created_date": "2024-01-01"},
        {"product_id": "A002", "name": "Widget Beta", "price": 20.00,
         "stock_quantity": 100, "sku": "WB-002", "created_date": "2024-02-01"},
        {"product_id": "A003", "name": "Widget Gamma", "price": 30.00,
         "stock_quantity": 75, "sku": "WG-003", "created_date": "2024-03-01"},
    ]
    return _write_json(tmp_path / "clean.json", json.dumps(data))


@pytest.fixture()
def empty_json(tmp_path: Path) -> Path:
    """A JSON file containing an empty array."""
    return _write_json(tmp_path / "empty.json", "[]")


@pytest.fixture()
def single_object_json(tmp_path: Path) -> Path:
    """A JSON file containing a single top-level object (not an array)."""
    obj = {"product_id": "X001", "name": "Solo Item", "price": 9.99}
    return _write_json(tmp_path / "single_object.json", json.dumps(obj))


# ---------------------------------------------------------------------------
# Fixtures — rule files (JSON format)
# ---------------------------------------------------------------------------


@pytest.fixture()
def required_field_rules_json(tmp_path: Path) -> Path:
    """JSON rules file: required-field checks on 'name' and 'sku'."""
    rules = [
        {"name": "require_name", "type": "required_field",
         "field": "name", "severity": "error"},
        {"name": "require_sku", "type": "required_field",
         "field": "sku", "severity": "error"},
    ]
    return _write_json_rules(tmp_path / "required_rules.json", json.dumps(rules))


@pytest.fixture()
def all_rule_types_json(tmp_path: Path) -> Path:
    """JSON rules file covering all six rule types against the products JSON."""
    rules = [
        {"name": "require_name", "type": "required_field",
         "field": "name", "severity": "error"},
        {"name": "require_sku", "type": "required_field",
         "field": "sku", "severity": "warning"},
        {"name": "require_category", "type": "required_field",
         "field": "category", "severity": "info"},
        {"name": "stock_type_check", "type": "type_check",
         "field": "stock_quantity", "expected_type": "integer",
         "severity": "error"},
        {"name": "sku_format", "type": "regex",
         "field": "sku", "pattern": "^[A-Z0-9-]+$",
         "severity": "error"},
        {"name": "price_range", "type": "numeric_range",
         "field": "price", "min": 0, "max": 10000,
         "severity": "error"},
        {"name": "unique_sku", "type": "uniqueness",
         "field": "sku", "severity": "error"},
        {"name": "created_date_type", "type": "type_check",
         "field": "created_date", "expected_type": "date",
         "severity": "warning"},
    ]
    return _write_json_rules(tmp_path / "all_rules.json", json.dumps(rules))


@pytest.fixture()
def clean_rules_json(tmp_path: Path) -> Path:
    """JSON rules file that will produce zero violations against clean_json."""
    rules = [
        {"name": "require_name", "type": "required_field",
         "field": "name", "severity": "error"},
        {"name": "price_range", "type": "numeric_range",
         "field": "price", "min": 0, "max": 10000,
         "severity": "error"},
        {"name": "unique_sku", "type": "uniqueness",
         "field": "sku", "severity": "error"},
    ]
    return _write_json_rules(tmp_path / "clean_rules.json", json.dumps(rules))


# ---------------------------------------------------------------------------
# 1. Data parsing — load_data with JSON
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_load_json_returns_dataset(products_json: Path) -> None:
    """load_data on a valid JSON array returns a Dataset (not a ParseError)."""
    result = load_data(str(products_json))
    assert isinstance(result, Dataset)


@pytest.mark.integration
def test_load_json_record_count(products_json: Path) -> None:
    """Dataset has the expected number of records (3 array elements)."""
    dataset = load_data(str(products_json))
    assert isinstance(dataset, Dataset)
    assert dataset.record_count == 3


@pytest.mark.integration
def test_load_json_source_file_stored(products_json: Path) -> None:
    """Dataset.source_file matches the path that was loaded."""
    dataset = load_data(str(products_json))
    assert isinstance(dataset, Dataset)
    assert dataset.source_file == str(products_json)


@pytest.mark.integration
def test_load_json_field_names_from_objects(products_json: Path) -> None:
    """Field names on each record come from the JSON object keys."""
    dataset = load_data(str(products_json))
    assert isinstance(dataset, Dataset)
    first = dataset.records[0]
    assert "product_id" in first.fields
    assert "name" in first.fields
    assert "price" in first.fields
    assert "stock_quantity" in first.fields


@pytest.mark.integration
def test_load_json_field_values(products_json: Path) -> None:
    """First record has the expected field values."""
    dataset = load_data(str(products_json))
    assert isinstance(dataset, Dataset)
    first = dataset.records[0]
    assert first.fields["name"] == "Wireless Keyboard"
    assert first.fields["price"] == 49.99


@pytest.mark.integration
def test_load_json_empty_array_returns_empty_dataset(empty_json: Path) -> None:
    """A JSON file with an empty array returns a Dataset with zero records."""
    result = load_data(str(empty_json))
    assert isinstance(result, Dataset)
    assert result.record_count == 0


@pytest.mark.integration
def test_load_json_single_object_wrapped_in_dataset(
    single_object_json: Path,
) -> None:
    """A top-level JSON object is wrapped into a single-record Dataset."""
    result = load_data(str(single_object_json))
    assert isinstance(result, Dataset)
    assert result.record_count == 1
    assert result.records[0].fields["name"] == "Solo Item"


@pytest.mark.integration
def test_load_json_missing_file_returns_parse_error(tmp_path: Path) -> None:
    """A non-existent JSON path returns a ParseError, not a Dataset."""
    result = load_data(str(tmp_path / "nonexistent.json"))
    assert isinstance(result, ParseError)


@pytest.mark.integration
def test_load_json_parse_error_contains_file_path(tmp_path: Path) -> None:
    """ParseError.file_path identifies the missing file."""
    missing = str(tmp_path / "missing.json")
    result = load_data(missing)
    assert isinstance(result, ParseError)
    assert "missing.json" in result.file_path or "missing.json" in result.message


@pytest.mark.integration
def test_load_json_invalid_syntax_returns_parse_error(tmp_path: Path) -> None:
    """A file with invalid JSON syntax returns a ParseError."""
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    result = load_data(str(bad_file))
    assert isinstance(result, ParseError)


# ---------------------------------------------------------------------------
# 2. Rule loading — load_rules from JSON
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_load_json_rules_returns_list(required_field_rules_json: Path) -> None:
    """load_rules on a valid JSON rules file returns a list of Rule objects."""
    result = load_rules(str(required_field_rules_json))
    assert isinstance(result, list)
    assert len(result) == 2


@pytest.mark.integration
def test_load_json_rules_names(required_field_rules_json: Path) -> None:
    """Loaded rules have the names defined in the JSON rules file."""
    rules = load_rules(str(required_field_rules_json))
    assert isinstance(rules, list)
    names = [r.name for r in rules]
    assert "require_name" in names
    assert "require_sku" in names


@pytest.mark.integration
def test_load_json_rules_severity(required_field_rules_json: Path) -> None:
    """Loaded rules carry the severity specified in the JSON rules file."""
    rules = load_rules(str(required_field_rules_json))
    assert isinstance(rules, list)
    for rule in rules:
        assert rule.severity == Severity.ERROR


@pytest.mark.integration
def test_load_json_rules_all_types(all_rule_types_json: Path) -> None:
    """All six rule types load successfully from a single JSON rules file."""
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(rules, list)
    rule_types = {r.type.value for r in rules}
    assert "required_field" in rule_types
    assert "type_check" in rule_types
    assert "regex" in rule_types
    assert "numeric_range" in rule_types
    assert "uniqueness" in rule_types


@pytest.mark.integration
def test_load_json_rules_missing_file_returns_error(tmp_path: Path) -> None:
    """A non-existent JSON rules path returns a RuleLoadError."""
    result = load_rules(str(tmp_path / "nonexistent.json"))
    assert isinstance(result, RuleLoadError)


@pytest.mark.integration
def test_load_json_rules_invalid_syntax_returns_error(tmp_path: Path) -> None:
    """A JSON rules file with invalid syntax returns a RuleLoadError."""
    bad_rules = tmp_path / "bad_rules.json"
    bad_rules.write_text("[{not valid", encoding="utf-8")
    result = load_rules(str(bad_rules))
    assert isinstance(result, RuleLoadError)


# ---------------------------------------------------------------------------
# 3. Full pipeline — validate produces a ValidationResult
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_full_pipeline_returns_validation_result(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """The full pipeline (load_data → load_rules → validate) returns a ValidationResult."""
    from policy_dq.models import ValidationResult

    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert isinstance(result, ValidationResult)


@pytest.mark.integration
def test_full_pipeline_detects_violations(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """Validation of the products JSON with all-rule-types JSON produces violations."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert len(result.violations) > 0


@pytest.mark.integration
def test_full_pipeline_result_is_failed(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """Validation result is marked failed when error-severity violations exist."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert result.passed is False


@pytest.mark.integration
def test_full_pipeline_record_count_matches_dataset(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """ValidationResult.record_count equals the number of records in the dataset."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert result.record_count == dataset.record_count


@pytest.mark.integration
def test_full_pipeline_input_file_stored(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """ValidationResult.input_file matches the JSON path."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert result.input_file == str(products_json_with_violations)


@pytest.mark.integration
def test_full_pipeline_rule_source_stored(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """ValidationResult.rule_source matches the JSON rules path passed to validate."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert result.rule_source == str(all_rule_types_json)


@pytest.mark.integration
def test_full_pipeline_clean_data_passes(
    clean_json: Path, clean_rules_json: Path
) -> None:
    """Validation of clean JSON data with matching rules produces zero violations."""
    dataset = load_data(str(clean_json))
    rules = load_rules(str(clean_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_json))
    assert result.passed is True
    assert len(result.violations) == 0


@pytest.mark.integration
def test_full_pipeline_empty_dataset_no_violations(
    empty_json: Path, required_field_rules_json: Path
) -> None:
    """An empty JSON array produces no violations (no records to check)."""
    dataset = load_data(str(empty_json))
    rules = load_rules(str(required_field_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(required_field_rules_json))
    assert result.record_count == 0
    assert len(result.violations) == 0
    assert result.passed is True


# ---------------------------------------------------------------------------
# 4. Specific violation detection
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_required_field_violation_detected(
    products_json_with_violations: Path, required_field_rules_json: Path
) -> None:
    """Empty 'name' on index 4 and absent 'sku' on index 7 produce required_field violations."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(required_field_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(required_field_rules_json))
    name_violations = [v for v in result.violations if v.rule_name == "require_name"]
    sku_violations = [v for v in result.violations if v.rule_name == "require_sku"]

    # index 4 has empty name
    assert any(v.record_index == 4 for v in name_violations)
    # index 7 has no sku field
    assert any(v.record_index == 7 for v in sku_violations)


@pytest.mark.integration
def test_numeric_range_violation_detected(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """Price -12.00 on index 2 triggers the price_range numeric_range rule."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    price_violations = [v for v in result.violations if v.rule_name == "price_range"]
    record_indices = {v.record_index for v in price_violations}
    assert 2 in record_indices  # price = -12.00


@pytest.mark.integration
def test_type_check_violation_detected(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """Non-numeric stock_quantity 'forty' on index 3 triggers stock_type_check."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    type_violations = [v for v in result.violations if v.rule_name == "stock_type_check"]
    assert any(v.record_index == 3 for v in type_violations)


@pytest.mark.integration
def test_uniqueness_violation_detected(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """Duplicate sku 'WK-BLK-001' on indices 0 and 5 triggers unique_sku."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    uniqueness_violations = [v for v in result.violations if v.rule_name == "unique_sku"]
    assert len(uniqueness_violations) >= 2
    record_indices = {v.record_index for v in uniqueness_violations}
    assert 0 in record_indices
    assert 5 in record_indices


@pytest.mark.integration
def test_date_type_check_violation_detected(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """'not-a-date' on index 6 triggers the created_date_type type_check rule."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    date_violations = [v for v in result.violations if v.rule_name == "created_date_type"]
    assert any(v.record_index == 6 for v in date_violations)


@pytest.mark.integration
def test_violation_severity_matches_rule(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """Every violation's severity equals the severity of the rule that generated it."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    rule_severity = {r.name: r.severity for r in rules}
    result = validate(dataset, rules, rule_source=str(all_rule_types_json))

    for violation in result.violations:
        expected = rule_severity[violation.rule_name]
        assert violation.severity == expected, (
            f"Violation from rule '{violation.rule_name}' has severity "
            f"'{violation.severity}' but rule severity is '{expected}'"
        )


@pytest.mark.integration
def test_violation_summary_counts_consistent(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """summary.error_count + warning_count + info_count == len(violations)."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    s = result.summary
    assert s.error_count + s.warning_count + s.info_count == len(result.violations)


# ---------------------------------------------------------------------------
# 5. Severity threshold behaviour
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_severity_threshold_warning_fails_on_warnings(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """With threshold=warning, result fails when warning violations exist."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(
        dataset, rules,
        severity_threshold=Severity.WARNING,
        rule_source=str(all_rule_types_json),
    )
    # products JSON has require_sku (warning) and created_date_type (warning) violations
    assert result.passed is False


@pytest.mark.integration
def test_severity_threshold_info_fails_on_info(
    products_json_with_violations: Path, all_rule_types_json: Path
) -> None:
    """With threshold=info, result fails when any violation exists."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(
        dataset, rules,
        severity_threshold=Severity.INFO,
        rule_source=str(all_rule_types_json),
    )
    assert result.passed is False


@pytest.mark.integration
def test_severity_threshold_stored_in_result(
    products_json_with_violations: Path, required_field_rules_json: Path
) -> None:
    """The severity_threshold used is stored in the ValidationResult."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(required_field_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(
        dataset, rules,
        severity_threshold=Severity.WARNING,
        rule_source=str(required_field_rules_json),
    )
    assert result.severity_threshold == Severity.WARNING


# ---------------------------------------------------------------------------
# 6. Report generation — JSON report
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_generate_reports_creates_json_file(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """generate_reports writes a JSON report file to the output directory."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_files = list(output_dir.glob("*.json"))
    assert len(json_files) == 1


@pytest.mark.integration
def test_json_report_filename_pattern(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """JSON report filename follows the pattern {input_filename}_report_{timestamp}.json."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_files = list(output_dir.glob("*.json"))
    assert len(json_files) == 1
    filename = json_files[0].name
    assert filename.startswith("products_violations_report_")
    assert filename.endswith(".json")


@pytest.mark.integration
def test_json_report_is_valid_json(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """The JSON report file contains valid, parseable JSON."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_file = next(output_dir.glob("*.json"))
    parsed = json.loads(json_file.read_text(encoding="utf-8"))
    assert isinstance(parsed, dict)


@pytest.mark.integration
def test_json_report_contains_required_fields(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """JSON report contains all required top-level fields from the design schema."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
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
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """JSON report violations list matches the ValidationResult violations."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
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
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """generate_reports writes a Markdown report file to the output directory."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_files = list(output_dir.glob("*.md"))
    assert len(md_files) == 1


@pytest.mark.integration
def test_markdown_report_filename_pattern(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """Markdown report filename follows the pattern {input_filename}_report_{timestamp}.md."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_files = list(output_dir.glob("*.md"))
    assert len(md_files) == 1
    filename = md_files[0].name
    assert filename.startswith("products_violations_report_")
    assert filename.endswith(".md")


@pytest.mark.integration
def test_markdown_report_contains_summary_section(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """Markdown report contains a Summary section with key metadata."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_file = next(output_dir.glob("*.md"))
    content = md_file.read_text(encoding="utf-8")

    assert "## Summary" in content
    assert "products_violations" in content
    assert str(result.record_count) in content


@pytest.mark.integration
def test_markdown_report_contains_violations_table(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """Markdown report contains a violations table when violations exist."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert len(result.violations) > 0

    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    md_file = next(output_dir.glob("*.md"))
    content = md_file.read_text(encoding="utf-8")

    assert "Rule" in content
    assert "Field" in content
    assert "Severity" in content
    assert "Message" in content


@pytest.mark.integration
def test_markdown_report_all_passed_message(
    clean_json: Path, clean_rules_json: Path, tmp_path: Path
) -> None:
    """Markdown report shows 'All records passed' when there are no violations."""
    dataset = load_data(str(clean_json))
    rules = load_rules(str(clean_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_json))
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
    products_json_with_violations: Path,
    all_rule_types_json: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Console report output contains the input file name."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    print_console_report(result)

    captured = capsys.readouterr()
    assert "products_violations" in captured.out


@pytest.mark.integration
def test_console_report_contains_record_count(
    products_json_with_violations: Path,
    all_rule_types_json: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Console report output contains the total record count."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    print_console_report(result)

    captured = capsys.readouterr()
    assert str(result.record_count) in captured.out


@pytest.mark.integration
def test_console_report_contains_violation_count(
    products_json_with_violations: Path,
    all_rule_types_json: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Console report output contains the total violation count."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    print_console_report(result)

    captured = capsys.readouterr()
    assert str(len(result.violations)) in captured.out


@pytest.mark.integration
def test_console_report_shows_failed_status(
    products_json_with_violations: Path,
    all_rule_types_json: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Console report shows FAILED when violations exceed the threshold."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    assert result.passed is False
    print_console_report(result)

    captured = capsys.readouterr()
    assert "FAILED" in captured.out


@pytest.mark.integration
def test_console_report_shows_passed_status(
    clean_json: Path, clean_rules_json: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report shows PASSED when no violations exceed the threshold."""
    dataset = load_data(str(clean_json))
    rules = load_rules(str(clean_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_json))
    assert result.passed is True
    print_console_report(result)

    captured = capsys.readouterr()
    assert "PASSED" in captured.out


@pytest.mark.integration
def test_console_report_all_records_passed_message(
    clean_json: Path, clean_rules_json: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Console report prints 'All records passed' when there are no violations."""
    dataset = load_data(str(clean_json))
    rules = load_rules(str(clean_rules_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(clean_rules_json))
    print_console_report(result)

    captured = capsys.readouterr()
    assert "All records passed" in captured.out


# ---------------------------------------------------------------------------
# 9. Both report files created together
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_generate_reports_creates_both_files(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """generate_reports creates exactly one JSON and one Markdown file."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
    output_dir = tmp_path / "reports"
    generate_reports(result, str(output_dir))

    json_files = list(output_dir.glob("*.json"))
    md_files = list(output_dir.glob("*.md"))
    assert len(json_files) == 1
    assert len(md_files) == 1


@pytest.mark.integration
def test_generate_reports_creates_output_dir(
    products_json_with_violations: Path, all_rule_types_json: Path, tmp_path: Path
) -> None:
    """generate_reports creates the output directory if it does not exist."""
    dataset = load_data(str(products_json_with_violations))
    rules = load_rules(str(all_rule_types_json))
    assert isinstance(dataset, Dataset)
    assert isinstance(rules, list)

    result = validate(dataset, rules, rule_source=str(all_rule_types_json))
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
def test_public_api_validate_uses_sample_products_json() -> None:
    """The public API works end-to-end with the sample products.json file."""
    project_root = Path(__file__).parent.parent.parent
    sample_json = project_root / "sample_data" / "products.json"

    if not sample_json.exists():
        pytest.skip("sample_data/products.json not present")

    dataset = load_data(str(sample_json))
    assert isinstance(dataset, Dataset)
    assert dataset.record_count > 0
