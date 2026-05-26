# Implementation Plan: Policy-Driven Data Quality Validator

## Overview

Implement `policy-dq` as a Python 3.11+ library and CLI tool following the linear pipeline architecture defined in the design: rule loading → data parsing → validation → reporting. The implementation proceeds layer by layer — models first, then parsers and rule loaders in parallel, then validators, then reporters, then the CLI and public API — so each layer is fully tested before the next depends on it.

All code uses full PEP 484 type hints, `ruff` for linting/formatting, and `pytest` with `hypothesis` for property-based tests.

---

## Tasks

- [x] 1. Set up project structure and shared data models
  - Create the full `src/policy_dq/` directory tree: `parsers/`, `validators/`, `reporters/`, `rules/`, `mcp/` with `__init__.py` stubs
  - Create `tests/unit/` and `tests/integration/` with `__init__.py` stubs and a top-level `tests/conftest.py`
  - Implement `src/policy_dq/models.py` with all frozen dataclasses and enums: `Severity`, `SEVERITY_ORDER`, `RuleType`, `Rule`, `Field`, `Record`, `Dataset`, `Violation`, `ViolationSummary`, `ValidationResult`, `ParseError`, `RuleLoadError`
  - Ensure `Severity` and `RuleType` inherit from `str` for natural JSON serialization
  - Implement `ValidationResult.summary` property and `ViolationSummary.total` property
  - _Requirements: 1.1, 2.1, 6.1, 7.1, 9.1, 10.1, 12.1, 12.2, 12.3, 12.4, 13.1, 15.3, 19.7_

  - [x] 1.1 Implement `src/policy_dq/models.py`
    - All dataclasses, enums, type aliases, and computed properties as specified in the design
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 13.1_

  - [ ]* 1.2 Write unit tests for models (`tests/unit/test_models.py`)
    - Test `ViolationSummary.total`, `ValidationResult.summary`, `Severity` ordering via `SEVERITY_ORDER`
    - Test frozen dataclass immutability (assignment raises `FrozenInstanceError`)
    - _Requirements: 12.4_

- [x] 2. Implement CSV and JSON data parsers
  - [x] 2.1 Implement `src/policy_dq/parsers/csv_parser.py`
    - `parse_csv(file_path: str) -> Dataset | ParseError`
    - Handle: valid file, missing header, file not found, unreadable file, empty file (header only), UTF-8 encoding
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6_

  - [ ]* 2.2 Write unit tests for CSV parser (`tests/unit/test_csv_parser.py`)
    - Happy path, missing header, file not found, empty dataset, UTF-8 content
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6_

  - [x] 2.3 Implement `src/policy_dq/parsers/json_parser.py`
    - `parse_json(file_path: str) -> Dataset | ParseError`
    - Handle: top-level array, top-level object (wrap in single-element dataset), invalid JSON syntax, file not found, empty array
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

  - [ ]* 2.4 Write unit tests for JSON parser (`tests/unit/test_json_parser.py`)
    - Array input, object wrapping, invalid syntax, file not found, empty array
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

  - [x] 2.5 Implement `src/policy_dq/parsers/dispatcher.py`
    - `load_data(file_path: str) -> Dataset | ParseError`
    - Detect `.csv` vs `.json` extension and dispatch to the correct parser
    - _Requirements: 1.1, 2.1, 19.2_

- [x] 3. Implement rule loading from YAML, JSON, and schema validation
  - [x] 3.1 Implement `src/policy_dq/rules/yaml_loader.py`
    - `load_yaml_rules(file_path: str) -> list[dict] | RuleLoadError`
    - Handle: valid file, file not found, invalid YAML syntax
    - _Requirements: 3.1, 3.3, 3.4_

  - [x] 3.2 Implement `src/policy_dq/rules/json_loader.py`
    - `load_json_rules(file_path: str) -> list[dict] | RuleLoadError`
    - Handle: valid file, file not found, invalid JSON syntax
    - _Requirements: 4.1, 4.3, 4.4_

  - [x] 3.3 Implement `src/policy_dq/rules/schema.py`
    - `validate_and_build_rules(raw_rules: list[dict], source: str) -> list[Rule] | RuleLoadError`
    - Validate required fields (`name`, `type`, `field`), recognized `type` values, valid `severity` values, default severity to `error`
    - Validate rule-type-specific params: `numeric_range` with `min > max`, `regex` with invalid pattern
    - _Requirements: 3.2, 3.5, 4.2, 4.5, 12.1, 12.2, 20.1, 20.2, 20.3, 20.4, 20.5_

  - [ ]* 3.4 Write unit tests for YAML loader (`tests/unit/test_yaml_loader.py`)
    - Valid file, file not found, invalid YAML
    - _Requirements: 3.1, 3.3, 3.4_

  - [ ]* 3.5 Write unit tests for JSON rule loader (`tests/unit/test_json_loader.py`)
    - Valid file, file not found, invalid JSON
    - _Requirements: 4.1, 4.3, 4.4_

  - [ ]* 3.6 Write unit tests for rule schema validation (`tests/unit/test_rule_schema.py`)
    - Missing required fields, unrecognized type, invalid severity, `min > max`, invalid regex pattern, default severity assignment
    - _Requirements: 3.2, 4.2, 12.2, 20.1, 20.2, 20.3, 20.4, 20.5_

  - [x] 3.7 Implement `src/policy_dq/rules/loader.py`
    - `load_rules(source: str) -> list[Rule] | RuleLoadError`
    - Dispatch to YAML loader, JSON loader, or MCP client based on source string; call `schema.py` to normalize output
    - _Requirements: 3.1, 3.5, 4.1, 4.5, 5.1, 5.3, 19.1_

- [x] 4. Checkpoint — parsers and rule loaders
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Implement MCP rule source integration
  - [x] 5.1 Implement `src/policy_dq/mcp/auth.py`
    - `get_mcp_credentials() -> dict[str, str]`
    - Read MCP credentials exclusively from environment variables via `python-dotenv`; never accept as arguments
    - _Requirements: 5.4, 5.5_

  - [x] 5.2 Implement `src/policy_dq/mcp/client.py`
    - `fetch_rules_from_mcp(uri: str) -> list[dict] | RuleLoadError`
    - Connect to MCP source, fetch raw rule definitions; handle unreachable source and HTTP errors
    - Detect credentials in CLI args and return `RuleLoadError` immediately without connecting
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [x]* 5.3 Write unit tests for MCP auth (`tests/unit/test_mcp_auth.py`)
    - Credentials loaded from env, missing credentials handled gracefully
    - _Requirements: 5.4_

- [x] 6. Implement individual rule validators
  - [x] 6.1 Implement `src/policy_dq/validators/required_field.py`
    - `check_required_field(record: Record, rule: Rule) -> list[Violation]`
    - Violation when field missing; violation when field present but empty/null; no violation when present and non-empty
    - _Requirements: 6.1, 6.2, 6.3_

  - [ ]* 6.2 Write unit tests for required field validator (`tests/unit/test_required_field.py`)
    - Missing field, empty string, null value, valid non-empty value
    - _Requirements: 6.1, 6.2, 6.3_

  - [x] 6.3 Implement `src/policy_dq/validators/type_check.py`
    - `check_type(record: Record, rule: Rule) -> list[Violation]`
    - Support types: `string`, `integer`, `float`, `boolean` (`true`/`false`/`1`/`0`, case-insensitive), `date` (ISO 8601 `YYYY-MM-DD`)
    - No violation when value matches expected type
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6_

  - [ ]* 6.4 Write unit tests for type check validator (`tests/unit/test_type_check.py`)
    - Each supported type: valid value, invalid value, boundary cases (e.g., `"1"` as boolean)
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6_

  - [x] 6.5 Implement `src/policy_dq/validators/regex_rule.py`
    - `check_regex(record: Record, rule: Rule) -> list[Violation]`
    - Violation when value does not match pattern; no violation when it matches; violation when field absent or null; invalid pattern returns `RuleLoadError` (caught at load time in `schema.py`)
    - _Requirements: 8.1, 8.2, 8.3, 8.4_

  - [ ]* 6.6 Write unit tests for regex validator (`tests/unit/test_regex_rule.py`)
    - Match, no match, absent field, null value
    - _Requirements: 8.1, 8.2, 8.4_

  - [x] 6.7 Implement `src/policy_dq/validators/numeric_range.py`
    - `check_numeric_range(record: Record, rule: Rule) -> list[Violation]`
    - Violation when value < min, value > max, or value is non-numeric; no violation when within bounds (inclusive); support min-only and max-only rules
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6_

  - [ ]* 6.8 Write unit tests for numeric range validator (`tests/unit/test_numeric_range.py`)
    - Below min, above max, at boundary (inclusive), non-numeric value, min-only, max-only
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6_

  - [x] 6.9 Implement `src/policy_dq/validators/uniqueness.py`
    - `check_uniqueness(dataset: Dataset, rule: Rule) -> list[Violation]`
    - Dataset-level check: one violation per duplicate record; no violation when all values unique; violation for each record missing the field
    - _Requirements: 10.1, 10.2, 10.3_

  - [ ]* 6.10 Write unit tests for uniqueness validator (`tests/unit/test_uniqueness.py`)
    - All unique, duplicates present, field absent in some records
    - _Requirements: 10.1, 10.2, 10.3_

  - [x] 6.11 Implement `src/policy_dq/validators/cross_field.py`
    - `check_cross_field(record: Record, rule: Rule) -> list[Violation]`
    - Support operators `>=`, `<=`, `==`; violation when condition not satisfied; violation when either field absent; no violation when condition satisfied
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_

  - [ ]* 6.12 Write unit tests for cross-field validator (`tests/unit/test_cross_field.py`)
    - Each operator: passing, failing, missing field_a, missing field_b
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_

- [x] 7. Implement validation engine
  - [x] 7.1 Implement `src/policy_dq/validators/engine.py`
    - `validate(dataset: Dataset, rules: list[Rule], severity_threshold: Severity = Severity.ERROR) -> ValidationResult`
    - Dispatch each rule to the correct validator module based on `rule.type`
    - Apply dataset-level rules (uniqueness) once per dataset; apply record-level rules per record
    - Compute `passed` field: `True` iff no violation has severity at or above `severity_threshold`
    - Default `severity_threshold` to `Severity.ERROR`
    - _Requirements: 12.3, 13.1, 13.2, 13.3, 13.4, 13.5_

  - [ ]* 7.2 Write unit tests for validation engine (`tests/unit/test_engine.py`)
    - All rule types dispatched correctly, severity threshold pass/fail at each level, empty dataset, no rules
    - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5_

- [x] 8. Checkpoint — validators and engine
  - Ensure all tests pass, ask the user if questions arise.

- [x] 9. Implement reporters
  - [x] 9.1 Implement `src/policy_dq/reporters/console.py`
    - `print_console_report(result: ValidationResult) -> None`
    - Print: input file name, total record count, total violation count, violation counts by severity, overall pass/fail status
    - Print each violation's rule name, field name, record index, severity, and message
    - Print "all records passed" message when no violations
    - Handle zero-record datasets with violations
    - _Requirements: 14.1, 14.2, 14.3, 14.4_

  - [ ]* 9.2 Write unit tests for console reporter (`tests/unit/test_console_reporter.py`)
    - With violations, without violations, zero-record dataset with violations
    - _Requirements: 14.1, 14.2, 14.3, 14.4_

  - [x] 9.3 Implement `src/policy_dq/reporters/json_reporter.py`
    - `write_json_report(result: ValidationResult, output_dir: str) -> None`
    - File naming: `{input_filename}_report_{timestamp}.json`
    - Serialize full `ValidationResult` to the JSON schema defined in the design
    - Create output directory if it does not exist; log warning to stderr on I/O error without raising
    - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.6_

  - [ ]* 9.4 Write unit tests for JSON reporter (`tests/unit/test_json_reporter.py`)
    - Valid output, correct filename pattern, I/O error handling, valid JSON output
    - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.6_

  - [x] 9.5 Implement `src/policy_dq/reporters/markdown_reporter.py`
    - `write_markdown_report(result: ValidationResult, output_dir: str) -> None`
    - File naming: `{input_filename}_report_{timestamp}.md`
    - Summary section: input file, rule source, timestamp, record count, pass/fail, violation counts by severity
    - Violations table with columns: Rule, Field, Record, Severity, Message
    - "All records passed" section when no violations; include violations table even for zero-record datasets
    - _Requirements: 16.1, 16.2, 16.3, 16.4, 16.5, 16.6_

  - [ ]* 9.6 Write unit tests for Markdown reporter (`tests/unit/test_markdown_reporter.py`)
    - With violations (table present), without violations (pass message), zero-record dataset with violations
    - _Requirements: 16.1, 16.2, 16.3, 16.4, 16.5, 16.6_

- [x] 10. Implement property-based tests
  - [x] 10.1 Create Hypothesis strategies in `tests/strategies.py`
    - Define reusable strategies: `validation_result_strategy()`, `severity_strategy()`, `dataset_strategy()`, `required_field_rule_strategy()`, `numeric_range_rule_strategy()`, `numeric_record_strategy()`, `dataset_with_duplicates_strategy()`, `uniqueness_rule_strategy()`, `rule_definitions_strategy()`, `rule_strategy()`, `record_strategy()`, `type_check_rule_strategy()`, `record_with_typed_value_strategy()`, `cross_field_rule_strategy()`, `record_with_two_fields_strategy()`
    - _Requirements: 15.5, 13.1, 13.2, 13.3, 13.4, 6.1, 6.2, 6.3, 9.1–9.6, 10.1, 10.2, 3.5, 4.5, 12.3, 12.4, 7.1–7.6, 11.1–11.5, 14.1, 14.2, 14.3_

  - [x]* 10.2 Write property test: JSON report round-trip (Property 1)
    - **Property 1: JSON Report Round-Trip**
    - **Validates: Requirements 15.5**
    - Serialize `ValidationResult` to JSON and deserialize; assert all fields, violations, and pass/fail are identical
    - Tag: `Feature: policy-driven-data-quality-validator, Property 1: JSON report round-trip`
    - `@settings(max_examples=100)`

  - [x]* 10.3 Write property test: severity threshold pass/fail consistency (Property 2)
    - **Property 2: Severity Threshold Pass/Fail Consistency**
    - **Validates: Requirements 13.1, 13.2, 13.3, 13.4**
    - Assert `result.passed == not any(SEVERITY_ORDER[v.severity] >= SEVERITY_ORDER[threshold] for v in result.violations)`
    - Tag: `Feature: policy-driven-data-quality-validator, Property 2: severity threshold pass/fail consistency`
    - `@settings(max_examples=100)`

  - [x]* 10.4 Write property test: required field violation completeness (Property 3)
    - **Property 3: Required Field Violation Completeness**
    - **Validates: Requirements 6.1, 6.2, 6.3**
    - Assert exactly one violation per record missing/empty the required field; zero violations for records with non-empty field
    - Tag: `Feature: policy-driven-data-quality-validator, Property 3: required field violation completeness`
    - `@settings(max_examples=100)`

  - [x]* 10.5 Write property test: numeric range boundary correctness (Property 4)
    - **Property 4: Numeric Range Boundary Correctness**
    - **Validates: Requirements 9.1, 9.2, 9.3, 9.4, 9.5, 9.6**
    - Assert violation iff value < min or value > max; assert violation for non-numeric values
    - Tag: `Feature: policy-driven-data-quality-validator, Property 4: numeric range boundary correctness`
    - `@settings(max_examples=100)`

  - [x]* 10.6 Write property test: uniqueness violation symmetry (Property 5)
    - **Property 5: Uniqueness Violation Symmetry**
    - **Validates: Requirements 10.1, 10.2**
    - Assert exactly N violations for a value appearing in N records (N ≥ 2); zero violations for unique values
    - Tag: `Feature: policy-driven-data-quality-validator, Property 5: uniqueness violation symmetry`
    - `@settings(max_examples=100)`

  - [x]* 10.7 Write property test: rule normalization equivalence (Property 6)
    - **Property 6: Rule Normalization Equivalence**
    - **Validates: Requirements 3.5, 4.5, 5.3**
    - Assert YAML-loaded and JSON-loaded rules from identical definitions produce identical `list[Rule]` outputs
    - Tag: `Feature: policy-driven-data-quality-validator, Property 6: rule normalization equivalence`
    - `@settings(max_examples=100)`

  - [x]* 10.8 Write property test: violation severity inheritance (Property 7)
    - **Property 7: Violation Severity Inheritance**
    - **Validates: Requirements 12.3**
    - Assert every `Violation.severity` equals the severity of the rule that generated it
    - Tag: `Feature: policy-driven-data-quality-validator, Property 7: violation severity inheritance`
    - `@settings(max_examples=100)`

  - [x]* 10.9 Write property test: violation count consistency (Property 8)
    - **Property 8: Violation Count Consistency**
    - **Validates: Requirements 12.4**
    - Assert `summary.error_count + summary.warning_count + summary.info_count == len(result.violations)`
    - Tag: `Feature: policy-driven-data-quality-validator, Property 8: violation count consistency`
    - `@settings(max_examples=100)`

  - [x]* 10.10 Write property test: type-check violation correctness (Property 9)
    - **Property 9: Type-Check Violation Correctness**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6**
    - Assert violation iff field value cannot be interpreted as the expected type
    - Tag: `Feature: policy-driven-data-quality-validator, Property 9: type-check violation correctness`
    - `@settings(max_examples=100)`

  - [x]* 10.11 Write property test: cross-field condition correctness (Property 10)
    - **Property 10: Cross-Field Condition Correctness**
    - **Validates: Requirements 11.1, 11.2, 11.3, 11.5**
    - Assert violation iff field values do not satisfy the specified operator condition when both fields are present
    - Tag: `Feature: policy-driven-data-quality-validator, Property 10: cross-field condition correctness`
    - `@settings(max_examples=100)`

  - [x]* 10.12 Write property test: console report contains required fields (Property 11)
    - **Property 11: Console Report Contains Required Fields**
    - **Validates: Requirements 14.1, 14.2, 14.3**
    - Capture stdout; assert output contains input file name, record count, violation count, severity counts, and pass/fail status
    - Tag: `Feature: policy-driven-data-quality-validator, Property 11: console report contains required fields`
    - `@settings(max_examples=100)`

- [x] 11. Checkpoint — reporters and property tests
  - Ensure all tests pass, ask the user if questions arise.

- [x] 12. Implement CLI and public API
  - [x] 12.1 Implement `src/policy_dq/cli.py`
    - `validate` command: `policy-dq validate <input-file> --rules <source> [--output-dir <path>] [--severity-threshold <level>]`
    - `summarize` command: `policy-dq summarize <report.json>`
    - `validate`: delegate to `load_rules`, `load_data`, `validate`, reporters; exit code 0 on pass, 1 on fail or error
    - `summarize`: parse JSON report, call `print_console_report`; exit 1 on file not found, invalid JSON, or missing fields
    - Catch `ParseError` and `RuleLoadError`, print `.message` to stderr, exit 1
    - No business logic in CLI — delegate everything
    - _Requirements: 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7, 18.1, 18.2, 18.3_

  - [x] 12.2 Implement `src/policy_dq/__init__.py` public API
    - Export `load_rules`, `load_data`, `validate`, `generate_reports` from the top-level namespace
    - `generate_reports(result: ValidationResult, output_dir: str) -> None` calls both JSON and Markdown reporters
    - All functions fully type-hinted
    - _Requirements: 19.1, 19.2, 19.3, 19.4, 19.5, 19.6, 19.7_

  - [ ]* 12.3 Write unit tests for CLI (`tests/unit/test_cli.py`)
    - Missing required args, invalid severity threshold, error exit codes
    - _Requirements: 17.5, 17.6_

- [ ] 13. Write integration tests
  - [x] 13.1 Write `tests/integration/test_validate_csv_flow.py`
    - Full pipeline: CSV input → YAML rules → validate → all three reports generated
    - _Requirements: 1.1, 3.1, 14.1, 15.1, 16.1_

  - [x] 13.2 Write `tests/integration/test_validate_json_flow.py`
    - Full pipeline: JSON input → JSON rules → validate → all three reports generated
    - _Requirements: 2.1, 4.1, 14.1, 15.1, 16.1_

  - [x] 13.3 Write `tests/integration/test_cli_validate.py`
    - CLI `validate` command with real sample files; verify exit code 0 on pass, 1 on fail
    - _Requirements: 17.1, 17.2, 17.3, 17.4, 17.5, 17.6_

  - [x] 13.4 Write `tests/integration/test_cli_summarize.py`
    - CLI `summarize` command with a pre-generated JSON report; verify console output and exit codes
    - _Requirements: 18.1, 18.2, 18.3_

  - [ ] 13.5 Write `tests/integration/test_mcp_integration.py`
    - MCP rule loading with a mock HTTP server using `httpx` test transport; verify rules normalized correctly
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [ ] 13.6 Write `tests/integration/test_severity_threshold.py`
    - Pass/fail behavior across all three threshold levels (`error`, `warning`, `info`) with mixed-severity violations
    - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5_

- [x] 14. Add sample assets and wire up entry point
  - [x] 14.1 Create sample CSV and JSON data files in `sample_data/`
    - At least one CSV and one JSON file with realistic field names and values for manual testing
    - _Requirements: 1.1, 2.1_

  - [x] 14.2 Create sample YAML and JSON rule files in `sample_rules/`
    - Cover all six rule types; include at least one rule of each severity level
    - _Requirements: 3.1, 4.1, 12.1_

  - [x] 14.3 Verify `pyproject.toml` entry point `policy-dq = "policy_dq.cli:cli"` is correct and `uv run policy-dq --help` works
    - _Requirements: 17.1, 18.1_

- [x] 15. Final checkpoint — full test suite
  - Ensure all tests pass, ask the user if questions arise.

---

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Each task references specific requirements for traceability
- Property tests in task 10 all live in `tests/unit/test_properties.py` with strategies in `tests/strategies.py`
- Checkpoints at tasks 4, 8, 11, and 15 ensure incremental validation at each architectural layer
- The `cross_field` validator (task 6.11) must handle numeric comparison for `>=`/`<=` and equality for `==`
- MCP credentials must never appear in CLI args or source code — enforced in `mcp/auth.py` and `mcp/client.py`
- All reporters must handle I/O errors gracefully (log to stderr, do not raise)

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1", "2.3", "3.1", "3.2", "3.3"] },
    { "id": 2, "tasks": ["2.2", "2.4", "2.5", "3.4", "3.5", "3.6", "3.7"] },
    { "id": 3, "tasks": ["5.1", "5.2", "6.1", "6.3", "6.5", "6.7", "6.9", "6.11"] },
    { "id": 4, "tasks": ["5.3", "6.2", "6.4", "6.6", "6.8", "6.10", "6.12"] },
    { "id": 5, "tasks": ["7.1"] },
    { "id": 6, "tasks": ["7.2", "9.1", "9.3", "9.5"] },
    { "id": 7, "tasks": ["9.2", "9.4", "9.6", "10.1"] },
    { "id": 8, "tasks": ["10.2", "10.3", "10.4", "10.5", "10.6", "10.7", "10.8", "10.9", "10.10", "10.11", "10.12"] },
    { "id": 9, "tasks": ["12.1", "12.2"] },
    { "id": 10, "tasks": ["12.3", "13.1", "13.2", "13.3", "13.4", "13.5", "13.6"] },
    { "id": 11, "tasks": ["14.1", "14.2", "14.3"] }
  ]
}
```
