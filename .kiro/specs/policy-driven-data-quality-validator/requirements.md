# Requirements Document

## Introduction

The Policy-Driven Data Quality Validator (`policy-dq`) is a Python 3.11+ library and CLI tool that validates structured data files (CSV and JSON) against configurable business and data-quality policy rules. Rules are loaded from local YAML/JSON files or MCP-backed sources. The system generates structured validation reports in console, JSON, and Markdown formats, and exposes both a CLI and a reusable Python API.

## Glossary

- **Validator**: The core engine that applies policy rules to a parsed dataset and produces a validation result.
- **Parser**: A module responsible for reading and deserializing a supported input file (CSV or JSON) into an in-memory dataset.
- **Rule**: A single, named policy check that defines a condition to be evaluated against one or more fields in a dataset record.
- **Rule_Loader**: A module responsible for reading and normalizing rules from a rule source (YAML file, JSON file, or MCP-backed source).
- **Dataset**: An in-memory collection of records loaded from an input file.
- **Record**: A single row (CSV) or object (JSON array element) within a Dataset.
- **Field**: A named attribute within a Record.
- **Validation_Result**: A structured object containing the outcome of validating a Dataset against a set of Rules, including per-record violations and a pass/fail determination.
- **Violation**: A single rule failure for a specific Record and Field, including the rule name, severity, and a human-readable message.
- **Severity**: A classification of a Violation's impact. Supported levels: `error`, `warning`, `info`.
- **Severity_Threshold**: A configurable level above which the presence of any Violation causes the overall validation to be considered failed.
- **Reporter**: A module that formats and writes a Validation_Result to a specific output format (console, JSON, or Markdown).
- **CLI**: The command-line interface entry point (`policy-dq`) built with Click.
- **API**: The public Python interface exposing core functions for programmatic use.
- **MCP_Source**: An MCP-backed rule source identified by a URI or connection string.
- **Output_Dir**: A filesystem directory path where generated report files are written.

---

## Requirements

### Requirement 1: Parse CSV Input Files

**User Story:** As a data engineer, I want to validate CSV files, so that I can check tabular data exports against quality policies.

#### Acceptance Criteria

1. WHEN a valid CSV file path is provided, THE Parser SHALL load the file and return a Dataset where each row is a Record with Field names taken from the header row.
2. WHEN a CSV file has no header row, THE Parser SHALL return a descriptive error indicating the file is missing column headers.
3. IF a CSV file path does not exist or is not readable, THEN THE Parser SHALL return a descriptive error message identifying the file path.
4. IF a CSV file is empty (zero data rows after the header), THEN THE Parser SHALL return an empty Dataset with zero Records and emit a warning.
5. THE Parser SHALL support CSV files encoded in UTF-8.
6. IF a CSV file path is provided but the file does not exist, THEN THE Parser SHALL return a file-not-found error and SHALL NOT treat the missing file as an empty Dataset.

---

### Requirement 2: Parse JSON Input Files

**User Story:** As a data engineer, I want to validate JSON files, so that I can check API response snapshots and configuration exports against quality policies.

#### Acceptance Criteria

1. WHEN a valid JSON file path is provided containing a top-level array, THE Parser SHALL load the file and return a Dataset where each array element is a Record.
2. WHEN a JSON file contains a top-level object rather than an array, THE Parser SHALL wrap the object in a single-element Dataset and return it.
3. IF a JSON file contains invalid JSON syntax, THEN THE Parser SHALL return a descriptive error identifying the file path and the parse error.
4. IF a JSON file path does not exist or is not readable, THEN THE Parser SHALL return a descriptive error message identifying the file path.
5. IF a JSON file is an empty array, THEN THE Parser SHALL return an empty Dataset with zero Records and emit a warning.

---

### Requirement 3: Load Rules from a Local YAML File

**User Story:** As a data engineer, I want to define validation rules in a YAML file, so that I can version-control and share policy configurations easily.

#### Acceptance Criteria

1. WHEN a valid YAML rules file path is provided, THE Rule_Loader SHALL parse the file and return a list of Rules.
2. WHEN a YAML rules file contains a rule with an unrecognized rule type, THE Rule_Loader SHALL return a descriptive error identifying the rule name and the unrecognized type.
3. IF a YAML rules file path does not exist or is not readable, THEN THE Rule_Loader SHALL return a descriptive error identifying the file path.
4. IF a YAML rules file contains invalid YAML syntax, THEN THE Rule_Loader SHALL return a descriptive error identifying the file path and the parse error.
5. THE Rule_Loader SHALL normalize all loaded Rules into a canonical in-memory representation regardless of whether the source was YAML or JSON.

---

### Requirement 4: Load Rules from a Local JSON File

**User Story:** As a data engineer, I want to define validation rules in a JSON file, so that I can integrate rule definitions with JSON-native tooling and pipelines.

#### Acceptance Criteria

1. WHEN a valid JSON rules file path is provided, THE Rule_Loader SHALL parse the file and return a list of Rules.
2. WHEN a JSON rules file contains a rule with an unrecognized rule type, THE Rule_Loader SHALL return a descriptive error identifying the rule name and the unrecognized type.
3. IF a JSON rules file path does not exist or is not readable, THEN THE Rule_Loader SHALL return a descriptive error identifying the file path.
4. IF a JSON rules file contains invalid JSON syntax, THEN THE Rule_Loader SHALL return a descriptive error identifying the file path and the parse error.
5. THE Rule_Loader SHALL normalize all loaded Rules into the same canonical in-memory representation as YAML-loaded Rules.

---

### Requirement 5: Load Rules from an MCP-Backed Source

**User Story:** As a platform engineer, I want to load validation rules from a centralized MCP-backed source, so that policy changes are applied consistently across all validation runs without updating local files.

#### Acceptance Criteria

1. WHEN a valid MCP_Source URI is provided, THE Rule_Loader SHALL connect to the MCP_Source and return a list of Rules.
2. IF the MCP_Source is unreachable or returns an error, THEN THE Rule_Loader SHALL return a descriptive error identifying the MCP_Source URI and the failure reason.
3. WHEN rules are successfully retrieved from an MCP_Source, THE Rule_Loader SHALL normalize the retrieved Rules into the same canonical in-memory representation as locally loaded Rules.
4. WHERE MCP authentication credentials are required, THE Rule_Loader SHALL read them from environment variables and SHALL NOT accept them as command-line arguments or hardcode them in source code.
5. IF MCP authentication credentials are detected as command-line arguments, THEN THE Rule_Loader SHALL return a descriptive error and exit immediately without attempting to connect to the MCP_Source.

---

### Requirement 6: Validate Required Fields

**User Story:** As a data steward, I want to enforce that mandatory fields are present and non-empty in every record, so that downstream systems receive complete data.

#### Acceptance Criteria

1. WHEN a required-field Rule is applied to a Record that is missing the specified Field, THE Validator SHALL produce a Violation with the rule name, the missing Field name, and a message stating the field is required.
2. WHEN a required-field Rule is applied to a Record where the specified Field is present but contains an empty string or null value, THE Validator SHALL produce a Violation with the rule name, the Field name, and a message stating the field must not be empty.
3. WHEN a required-field Rule is applied to a Record where the specified Field is present and non-empty, THE Validator SHALL produce no Violation for that Record and Field.

---

### Requirement 7: Validate Field Types

**User Story:** As a data steward, I want to enforce that fields contain values of the expected data type, so that type mismatches are caught before data reaches downstream systems.

#### Acceptance Criteria

1. WHEN a type-check Rule specifying type `string` is applied to a Record, THE Validator SHALL produce a Violation if the Field value cannot be interpreted as a string.
2. WHEN a type-check Rule specifying type `integer` is applied to a Record, THE Validator SHALL produce a Violation if the Field value cannot be parsed as a whole number.
3. WHEN a type-check Rule specifying type `float` is applied to a Record, THE Validator SHALL produce a Violation if the Field value cannot be parsed as a decimal number.
4. WHEN a type-check Rule specifying type `boolean` is applied to a Record, THE Validator SHALL produce a Violation if the Field value is not one of the accepted boolean representations (`true`, `false`, `1`, `0`, case-insensitive).
5. WHEN a type-check Rule specifying type `date` is applied to a Record, THE Validator SHALL produce a Violation if the Field value does not conform to the ISO 8601 date format (`YYYY-MM-DD`).
6. WHEN a type-check Rule is applied to a Record where the Field value matches the expected type, THE Validator SHALL produce no Violation for that Record and Field, even if the value is also interpretable as another type.

---

### Requirement 8: Validate Fields Against Regular Expressions

**User Story:** As a data steward, I want to enforce that fields match a defined pattern, so that values like email addresses, phone numbers, and codes conform to expected formats.

#### Acceptance Criteria

1. WHEN a regex Rule is applied to a Record where the Field value does not match the specified regular expression pattern, THE Validator SHALL produce a Violation with the rule name, the Field name, the actual value, and the expected pattern.
2. WHEN a regex Rule is applied to a Record where the Field value matches the specified regular expression pattern, THE Validator SHALL produce no Violation for that Record and Field.
3. IF a regex Rule specifies an invalid regular expression pattern, THEN THE Validator SHALL first check whether the specified Field is present in the Record, and SHALL return a descriptive error identifying the rule name and the invalid pattern only after confirming field presence.
4. WHEN a regex Rule is applied to a Record where the Field is absent or null, THE Validator SHALL produce a Violation indicating the field is missing or null.

---

### Requirement 9: Validate Numeric Range

**User Story:** As a data steward, I want to enforce that numeric fields fall within a defined minimum and maximum range, so that out-of-range values like invalid ages or negative prices are flagged.

#### Acceptance Criteria

1. WHEN a numeric-range Rule with a `min` value is applied to a Record where the Field value is less than `min`, THE Validator SHALL produce a Violation stating the value is below the minimum.
2. WHEN a numeric-range Rule with a `max` value is applied to a Record where the Field value is greater than `max`, THE Validator SHALL produce a Violation stating the value is above the maximum.
3. WHEN a numeric-range Rule specifies only a `min` bound, THE Validator SHALL validate that the Field value is greater than or equal to `min` and SHALL produce no Violation when the condition is satisfied.
4. WHEN a numeric-range Rule specifies only a `max` bound, THE Validator SHALL validate that the Field value is less than or equal to `max` and SHALL produce no Violation when the condition is satisfied.
5. WHEN a numeric-range Rule with both `min` and `max` is applied to a Record where the Field value falls within the range (inclusive), THE Validator SHALL produce no Violation for that Record and Field.
6. WHEN a numeric-range Rule is applied to a Record where the Field value cannot be parsed as a number, THE Validator SHALL produce a Violation stating the value is not numeric.
7. IF a numeric-range Rule specifies a `min` value greater than its `max` value, THEN THE Validator SHALL return a descriptive error identifying the rule name before processing any Records.

---

### Requirement 10: Validate Field Uniqueness

**User Story:** As a data steward, I want to enforce that a field contains only unique values across all records in the dataset, so that duplicate identifiers or keys are detected.

#### Acceptance Criteria

1. WHEN a uniqueness Rule is applied to a Dataset where the specified Field contains duplicate values across two or more Records, THE Validator SHALL produce a Violation for each duplicate Record identifying the Field name and the duplicate value.
2. WHEN a uniqueness Rule is applied to a Dataset where all values for the specified Field are unique, THE Validator SHALL produce no Violations for that Field.
3. WHEN a uniqueness Rule is applied to a Dataset where the specified Field is absent in one or more Records, THE Validator SHALL produce a Violation for each Record missing the Field.

---

### Requirement 11: Validate Cross-Field Conditions

**User Story:** As a data steward, I want to enforce relationships between two fields within the same record, so that logical inconsistencies like an end date before a start date are caught.

#### Acceptance Criteria

1. WHEN a cross-field Rule specifying `field_a >= field_b` is applied to a Record where the value of `field_a` is less than the value of `field_b`, THE Validator SHALL produce a Violation identifying both field names and their values.
2. WHEN a cross-field Rule specifying `field_a <= field_b` is applied to a Record where the value of `field_a` is greater than the value of `field_b`, THE Validator SHALL produce a Violation identifying both field names and their values.
3. WHEN a cross-field Rule specifying `field_a == field_b` is applied to a Record where the values differ, THE Validator SHALL produce a Violation identifying both field names and their values.
4. WHEN a cross-field Rule is applied to a Record where either referenced Field is absent, THE Validator SHALL produce a Violation indicating which Field is missing.
5. WHEN a cross-field Rule is applied to a Record where both fields satisfy the specified condition, THE Validator SHALL produce no Violation for that Record.

---

### Requirement 12: Assign Severity to Rules and Violations

**User Story:** As a data engineer, I want each rule to carry a severity level, so that I can distinguish critical data errors from informational warnings in the validation output.

#### Acceptance Criteria

1. THE Rule_Loader SHALL accept a `severity` field on each Rule with allowed values `error`, `warning`, and `info`.
2. WHEN a Rule does not specify a `severity`, THE Rule_Loader SHALL assign a default severity of `error`.
3. WHEN the Validator produces a Violation, THE Validator SHALL assign the Violation the same severity as the Rule that generated it, with no manual override permitted.
4. THE Validation_Result SHALL expose a count of Violations grouped by severity level.

---

### Requirement 13: Determine Pass/Fail Based on Severity Threshold

**User Story:** As a CI/CD pipeline operator, I want validation to fail only when violations exceed a configurable severity threshold, so that warnings do not block deployments while errors do.

#### Acceptance Criteria

1. WHEN a Severity_Threshold of `error` is configured and the Validation_Result contains at least one Violation with severity `error`, THE Validator SHALL mark the Validation_Result as failed.
2. WHEN a Severity_Threshold of `warning` is configured and the Validation_Result contains at least one Violation with severity `warning` or `error`, THE Validator SHALL mark the Validation_Result as failed.
3. WHEN a Severity_Threshold of `info` is configured and the Validation_Result contains at least one Violation of any severity, THE Validator SHALL mark the Validation_Result as failed.
4. WHEN the Validation_Result contains no Violations at or above the configured Severity_Threshold, THE Validator SHALL mark the Validation_Result as passed, even if lower-severity Violations are present.
5. THE Validator SHALL default to a Severity_Threshold of `error` when none is explicitly configured.

---

### Requirement 14: Generate a Console Summary Report

**User Story:** As a data engineer, I want a human-readable summary printed to the terminal after validation, so that I can quickly assess the outcome without opening a report file.

#### Acceptance Criteria

1. WHEN validation completes, THE Reporter SHALL print a console summary that includes: the input file name, total record count, total violation count, violation counts by severity, and the overall pass/fail status.
2. WHEN the Validation_Result contains Violations, THE Reporter SHALL print each Violation's rule name, Field name, Record identifier (row number or record index), severity, and message.
3. WHEN the Validation_Result contains no Violations, THE Reporter SHALL print a message confirming that all records passed validation.
4. WHEN the Validation_Result contains Violations but zero Records were processed, THE Reporter SHALL still print all Violations in the console summary.

---

### Requirement 15: Generate a JSON Validation Report

**User Story:** As a platform engineer, I want a machine-readable JSON report, so that downstream systems and dashboards can consume validation results programmatically.

#### Acceptance Criteria

1. WHEN validation completes and an Output_Dir is specified, THE Reporter SHALL write a JSON report file to the Output_Dir.
2. THE Reporter SHALL name the JSON report file using the pattern `{input_filename}_report_{timestamp}.json` where `timestamp` is in ISO 8601 format.
3. THE JSON report SHALL include: input file name, rule source, validation timestamp, total record count, pass/fail status, severity threshold used, and a list of all Violations each containing rule name, field name, record index, severity, and message.
4. THE Reporter SHALL produce valid, well-formed JSON that can be parsed without error.
5. FOR ALL valid Validation_Result objects, serializing to JSON and then deserializing SHALL produce an equivalent Validation_Result (round-trip property).
6. IF writing the JSON report fails due to an I/O error (such as insufficient permissions or disk space), THEN THE Reporter SHALL treat the validation as complete and SHALL NOT raise an exception that interrupts the validation workflow.

---

### Requirement 16: Generate a Markdown Validation Report

**User Story:** As a data steward, I want a Markdown report, so that I can include validation results in documentation, pull request comments, or wikis.

#### Acceptance Criteria

1. WHEN validation completes and an Output_Dir is specified, THE Reporter SHALL write a Markdown report file to the Output_Dir.
2. THE Reporter SHALL name the Markdown report file using the pattern `{input_filename}_report_{timestamp}.md` where `timestamp` is in ISO 8601 format.
3. THE Markdown report SHALL include a summary section with: input file name, rule source, validation timestamp, total record count, pass/fail status, and violation counts by severity.
4. WHEN the Validation_Result contains Violations, THE Markdown report SHALL include a violations table with columns: Rule, Field, Record, Severity, and Message.
5. WHEN the Validation_Result contains no Violations, THE Markdown report SHALL include a section stating all records passed validation.
6. WHEN the Validation_Result contains Violations but zero Records were processed, THE Markdown report SHALL still include the violations table.

---

### Requirement 17: CLI — `validate` Command

**User Story:** As a data engineer, I want a `policy-dq validate` command, so that I can run validation from the terminal or a CI/CD script.

#### Acceptance Criteria

1. WHEN `policy-dq validate <input-file> --rules <rules-source> --output-dir <path>` is executed with valid arguments, THE CLI SHALL invoke the Validator with the specified input file, rules source, and output directory, and print the console summary.
2. WHEN validation completes with a Validation_Result that is marked failed, THE CLI SHALL exit with a non-zero exit code.
3. WHEN validation completes with a Validation_Result that is marked passed, THE CLI SHALL exit with exit code 0.
4. WHEN `--severity-threshold <level>` is provided, THE CLI SHALL pass the specified Severity_Threshold to the Validator.
5. IF the `<input-file>` argument is not provided, THEN THE CLI SHALL print a usage error and exit with a non-zero exit code, regardless of whether other options are present.
6. IF the `--rules` option is not provided, THEN THE CLI SHALL print a usage error and exit with a non-zero exit code, regardless of whether other options are present.
7. THE CLI SHALL delegate all validation and reporting logic to the Validator and Reporter modules and SHALL NOT contain business logic.

---

### Requirement 18: CLI — `summarize` Command

**User Story:** As a data engineer, I want a `policy-dq summarize` command, so that I can re-display the summary of a previously generated JSON report without re-running validation.

#### Acceptance Criteria

1. WHEN `policy-dq summarize <report.json>` is executed with a valid JSON report file, THE CLI SHALL parse the report and print a console summary to standard output equivalent to the one produced during validation.
2. IF the provided file path does not exist or is not readable, THEN THE CLI SHALL print a descriptive error and exit with a non-zero exit code.
3. IF the provided file is not a valid JSON report produced by the Reporter, THEN THE CLI SHALL print a descriptive error identifying the missing or invalid fields and exit with a non-zero exit code.

---

### Requirement 19: Python API

**User Story:** As a Python developer, I want a clean programmatic API, so that I can integrate data quality validation into my own scripts, pipelines, and test suites without using the CLI.

#### Acceptance Criteria

1. THE API SHALL expose a `load_rules(source: str) -> list[Rule]` function that accepts a file path or MCP URI and returns a list of Rules.
2. THE API SHALL expose a `load_data(file_path: str) -> Dataset` function that accepts a CSV or JSON file path and returns a Dataset.
3. THE API SHALL expose a `validate(dataset: Dataset, rules: list[Rule], severity_threshold: str) -> Validation_Result` function that returns a Validation_Result.
4. THE API SHALL expose a `generate_reports(result: Validation_Result, output_dir: str) -> None` function that writes JSON and Markdown reports to the specified Output_Dir.
5. THE API SHALL be importable from the `policy_dq` package top-level namespace.
6. THE API SHALL be fully usable without invoking the CLI.
7. ALL public API functions SHALL include type hints on all parameters and return values.

---

### Requirement 20: Rule Schema Validation

**User Story:** As a data engineer, I want the system to validate rule definitions when they are loaded, so that misconfigured rules are caught immediately rather than causing silent failures during validation.

#### Acceptance Criteria

1. WHEN a rule definition is missing a required field (such as `name`, `type`, or `field`), THE Rule_Loader SHALL return a descriptive error identifying the rule and the missing field.
2. WHEN a rule definition is loaded with a recognized `type` value, THE Rule_Loader SHALL proceed normally without returning an error.
3. WHEN a rule definition contains an unrecognized `type` value, THE Rule_Loader SHALL return a descriptive error identifying the rule name and the unrecognized type.
4. WHEN a rule definition contains a `severity` value that is not one of `error`, `warning`, or `info`, THE Rule_Loader SHALL return a descriptive error identifying the rule name and the invalid severity value.
5. WHEN all rule definitions in a source are valid, THE Rule_Loader SHALL return the full list of Rules without error.
