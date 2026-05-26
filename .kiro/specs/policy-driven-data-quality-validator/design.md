# Design Document

## Overview

`policy-dq` is a Python 3.11+ library and CLI tool that validates structured data files (CSV and JSON) against configurable policy rules. Rules are loaded from local YAML/JSON files or MCP-backed sources. The system produces structured validation reports in console, JSON, and Markdown formats, and exposes both a CLI (`policy-dq`) and a reusable Python API.

The core data flow is a linear pipeline:

```
Rule Source (YAML/JSON/MCP)
        │
        ▼
   Rule_Loader  ──► list[Rule]
                         │
Input File (CSV/JSON)    │
        │                ▼
        ▼          Validator.validate()
     Parser  ──►  Dataset ──────────────► ValidationResult
                                                │
                                                ▼
                                           Reporter
                                    ┌──────────┼──────────┐
                                    ▼          ▼          ▼
                                Console     JSON       Markdown
```

Each stage is independently testable and replaceable. The CLI and Python API are thin wrappers over this pipeline.

---

## Architecture

### Design Principles

1. **Single responsibility per module** — parsers parse, validators validate, reporters report, rules load rules.
2. **Immutable data flow** — `Dataset`, `Rule`, and `ValidationResult` are read-only after construction; no stage mutates another stage's output.
3. **Fail-fast on configuration errors** — rule schema errors and invalid rule configurations are caught at load time, before any records are processed.
4. **Thin CLI** — `cli.py` contains only argument parsing and delegation; all business logic lives in the appropriate module.
5. **Secrets via environment** — MCP credentials are read exclusively from environment variables loaded by `python-dotenv`.

### Module Dependency Graph

```
cli.py
  └── policy_dq (public API __init__.py)
        ├── rules/loader.py
        │     ├── rules/yaml_loader.py
        │     ├── rules/json_loader.py
        │     └── mcp/client.py
        ├── parsers/csv_parser.py
        ├── parsers/json_parser.py
        ├── validators/engine.py
        │     └── validators/rules/ (one module per rule type)
        ├── reporters/console.py
        ├── reporters/json_reporter.py
        └── reporters/markdown_reporter.py

models.py  ◄── imported by all modules above (no circular deps)
```

`models.py` is the only module imported by all others. No module in `parsers/`, `validators/`, `reporters/`, or `rules/` imports from `cli.py`.

### Error Handling Strategy

The pipeline uses a `Result` pattern throughout rather than raising exceptions for expected failure modes (missing files, invalid syntax, schema errors). Each loader and parser returns either a success value or a structured `ParseError` / `RuleLoadError`. The CLI and API surface translate these into appropriate exit codes and exceptions respectively.

Unexpected errors (programming bugs, OS-level failures) are allowed to propagate as standard Python exceptions and are caught at the CLI boundary.

---

## Components and Interfaces

### `models.py` — Data Models

Central source of truth for all shared types. No business logic.

### `rules/` — Rule Loading

| Module | Responsibility |
|--------|---------------|
| `rules/loader.py` | Dispatch to YAML, JSON, or MCP loader based on source string; normalize output |
| `rules/yaml_loader.py` | Parse YAML rule files into raw dicts |
| `rules/json_loader.py` | Parse JSON rule files into raw dicts |
| `rules/schema.py` | Validate raw rule dicts against the rule schema; produce `Rule` objects |

**Public interface (`rules/loader.py`):**

```python
def load_rules(source: str) -> list[Rule] | RuleLoadError:
    """Load and normalize rules from a file path or MCP URI."""
```

### `parsers/` — Data Parsing

| Module | Responsibility |
|--------|---------------|
| `parsers/csv_parser.py` | Read CSV files into `Dataset` |
| `parsers/json_parser.py` | Read JSON files into `Dataset` |
| `parsers/dispatcher.py` | Detect file type and dispatch to the correct parser |

**Public interface (`parsers/dispatcher.py`):**

```python
def load_data(file_path: str) -> Dataset | ParseError:
    """Load a CSV or JSON file and return a Dataset."""
```

### `validators/` — Validation Engine

| Module | Responsibility |
|--------|---------------|
| `validators/engine.py` | Orchestrate rule application across all records |
| `validators/required_field.py` | `required_field` rule logic |
| `validators/type_check.py` | `type_check` rule logic |
| `validators/regex_rule.py` | `regex` rule logic |
| `validators/numeric_range.py` | `numeric_range` rule logic |
| `validators/uniqueness.py` | `uniqueness` rule logic (dataset-level) |
| `validators/cross_field.py` | `cross_field` rule logic |

**Public interface (`validators/engine.py`):**

```python
def validate(
    dataset: Dataset,
    rules: list[Rule],
    severity_threshold: Severity = Severity.ERROR,
) -> ValidationResult:
    """Apply all rules to the dataset and return a ValidationResult."""
```

Each rule validator module exposes a single function:

```python
# Example: validators/required_field.py
def check_required_field(record: Record, rule: Rule) -> list[Violation]:
    ...
```

The engine dispatches to the correct validator based on `rule.type`.

### `reporters/` — Report Generation

| Module | Responsibility |
|--------|---------------|
| `reporters/console.py` | Print human-readable summary to stdout |
| `reporters/json_reporter.py` | Write JSON report file |
| `reporters/markdown_reporter.py` | Write Markdown report file |

**Public interfaces:**

```python
# reporters/console.py
def print_console_report(result: ValidationResult) -> None: ...

# reporters/json_reporter.py
def write_json_report(result: ValidationResult, output_dir: str) -> None: ...

# reporters/markdown_reporter.py
def write_markdown_report(result: ValidationResult, output_dir: str) -> None: ...
```

### `mcp/` — MCP Integration

| Module | Responsibility |
|--------|---------------|
| `mcp/client.py` | Connect to MCP source, fetch raw rule definitions |
| `mcp/auth.py` | Read MCP credentials from environment variables |

**Public interface (`mcp/client.py`):**

```python
def fetch_rules_from_mcp(uri: str) -> list[dict] | RuleLoadError:
    """Fetch raw rule definitions from an MCP-backed source."""
```

Credentials are never passed as arguments; `mcp/auth.py` reads them from the environment via `python-dotenv`.

### `cli.py` — CLI Entry Point

Two commands: `validate` and `summarize`. Both delegate immediately to the public API.

```python
@cli.command()
@click.argument("input_file")
@click.option("--rules", required=True)
@click.option("--output-dir", default=None)
@click.option("--severity-threshold", default="error")
def validate(input_file, rules, output_dir, severity_threshold): ...

@cli.command()
@click.argument("report_file")
def summarize(report_file): ...
```

### `__init__.py` — Public Python API

```python
from policy_dq import load_rules, load_data, validate, generate_reports
```

---

## Data Models

All models are defined in `src/policy_dq/models.py` using Python dataclasses with `frozen=True` where immutability is required, and `__slots__` for memory efficiency on large datasets.

### `Severity`

```python
from enum import Enum

class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
```

`Severity` inherits from `str` so it serializes naturally to JSON without custom encoders.

Ordering for threshold comparison: `INFO < WARNING < ERROR`.

```python
SEVERITY_ORDER: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.WARNING: 1,
    Severity.ERROR: 2,
}
```

### `RuleType`

```python
class RuleType(str, Enum):
    REQUIRED_FIELD = "required_field"
    TYPE_CHECK = "type_check"
    REGEX = "regex"
    NUMERIC_RANGE = "numeric_range"
    UNIQUENESS = "uniqueness"
    CROSS_FIELD = "cross_field"
```

### `Rule`

```python
@dataclass(frozen=True)
class Rule:
    name: str                          # Unique rule identifier
    type: RuleType                     # Discriminator for validator dispatch
    field: str | None                  # Target field (None for cross_field)
    severity: Severity = Severity.ERROR
    # Type-specific parameters stored as a typed sub-config:
    params: RuleParams = field(default_factory=dict)
```

`RuleParams` is a `TypeAlias` for `dict[str, Any]`. Each validator module documents the keys it reads from `params`.

**Rule parameter schemas by type:**

| Rule Type | Required params | Optional params |
|-----------|----------------|-----------------|
| `required_field` | — | — |
| `type_check` | `expected_type: str` | — |
| `regex` | `pattern: str` | — |
| `numeric_range` | at least one of `min`, `max` | `min: float`, `max: float` |
| `uniqueness` | — | — |
| `cross_field` | `field_a: str`, `field_b: str`, `operator: str` | — |

### `Field`

```python
@dataclass(frozen=True)
class Field:
    name: str
    value: Any  # Raw value as loaded from the file
```

### `Record`

```python
@dataclass(frozen=True)
class Record:
    index: int                        # 0-based position in the dataset
    fields: dict[str, Any]            # field_name -> raw value

    def get(self, field_name: str) -> Any | None:
        return self.fields.get(field_name)

    def has_field(self, field_name: str) -> bool:
        return field_name in self.fields
```

### `Dataset`

```python
@dataclass(frozen=True)
class Dataset:
    source_file: str                  # Original file path
    records: tuple[Record, ...]       # Immutable sequence of records

    @property
    def record_count(self) -> int:
        return len(self.records)
```

### `Violation`

```python
@dataclass(frozen=True)
class Violation:
    rule_name: str
    field_name: str | None            # None for dataset-level violations
    record_index: int | None          # None for dataset-level violations
    severity: Severity
    message: str
```

### `ViolationSummary`

```python
@dataclass(frozen=True)
class ViolationSummary:
    error_count: int
    warning_count: int
    info_count: int

    @property
    def total(self) -> int:
        return self.error_count + self.warning_count + self.info_count
```

### `ValidationResult`

```python
@dataclass(frozen=True)
class ValidationResult:
    input_file: str
    rule_source: str
    timestamp: str                    # ISO 8601 UTC
    record_count: int
    violations: tuple[Violation, ...]
    severity_threshold: Severity
    passed: bool                      # True iff no violations at or above threshold

    @property
    def summary(self) -> ViolationSummary:
        return ViolationSummary(
            error_count=sum(1 for v in self.violations if v.severity == Severity.ERROR),
            warning_count=sum(1 for v in self.violations if v.severity == Severity.WARNING),
            info_count=sum(1 for v in self.violations if v.severity == Severity.INFO),
        )
```

### Error Types

```python
@dataclass(frozen=True)
class ParseError:
    file_path: str
    message: str

@dataclass(frozen=True)
class RuleLoadError:
    source: str
    message: str
    rule_name: str | None = None      # Set when error is rule-specific
```

### JSON Serialization Schema

The JSON report file produced by `reporters/json_reporter.py` follows this schema:

```json
{
  "input_file": "string",
  "rule_source": "string",
  "timestamp": "ISO 8601 string",
  "record_count": 0,
  "passed": true,
  "severity_threshold": "error",
  "summary": {
    "error_count": 0,
    "warning_count": 0,
    "info_count": 0,
    "total": 0
  },
  "violations": [
    {
      "rule_name": "string",
      "field_name": "string | null",
      "record_index": 0,
      "severity": "error",
      "message": "string"
    }
  ]
}
```

---

### Property-Based Testing Overview

A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.

Property-based testing is implemented using **Hypothesis** (already in `pyproject.toml`). Each property test is configured with `@settings(max_examples=100)` and tagged with a comment referencing the design property. Tag format: `Feature: policy-driven-data-quality-validator, Property {N}: {property_text}`

## Correctness Properties

### Property 1: JSON Report Round-Trip

*For any* valid `ValidationResult`, serializing it to JSON and then deserializing it SHALL produce an equivalent `ValidationResult` with identical field values, violation list, and pass/fail status.

**Validates: Requirements 15.5**

### Property 2: Severity Threshold Pass/Fail Consistency

*For any* `ValidationResult` and any severity threshold, the `passed` field SHALL be `True` if and only if no violation in the result has a severity at or above the threshold.

Formally: `result.passed == not any(SEVERITY_ORDER[v.severity] >= SEVERITY_ORDER[threshold] for v in result.violations)`

**Validates: Requirements 13.1, 13.2, 13.3, 13.4**

### Property 3: Required Field Violation Completeness

*For any* dataset and required-field rule, the validator SHALL produce exactly one violation per record that is missing the required field or has an empty/null value, and zero violations for records where the field is present and non-empty.

**Validates: Requirements 6.1, 6.2, 6.3**

### Property 4: Numeric Range Boundary Correctness

*For any* numeric-range rule with valid `min` and/or `max` bounds, and any record with a numeric field value, the validator SHALL produce a violation if and only if the value falls strictly outside the specified bounds (i.e., `value < min` or `value > max`). For non-numeric field values, the validator SHALL always produce a violation.

**Validates: Requirements 9.1, 9.2, 9.3, 9.4, 9.5, 9.6**

### Property 5: Uniqueness Violation Symmetry

*For any* dataset and uniqueness rule, if a field value appears in N records (N ≥ 2), the validator SHALL produce exactly N violations (one per duplicate record), and zero violations for field values that appear exactly once.

**Validates: Requirements 10.1, 10.2**

### Property 6: Rule Normalization Equivalence

*For any* set of rule definitions, loading them from a YAML-serialized form and loading the same definitions from a JSON-serialized form SHALL produce identical `list[Rule]` outputs — same rules, same order, same field values on every `Rule` object.

**Validates: Requirements 3.5, 4.5, 5.3**

### Property 7: Violation Severity Inheritance

*For any* rule with a given severity and any record that triggers a violation from that rule, the resulting `Violation.severity` SHALL equal the rule's severity — no more, no less, regardless of rule type.

**Validates: Requirements 12.3**

### Property 8: Violation Count Consistency

*For any* `ValidationResult`, the sum `summary.error_count + summary.warning_count + summary.info_count` SHALL equal `len(result.violations)`.

**Validates: Requirements 12.4**

### Property 9: Type-Check Violation Correctness

*For any* type-check rule specifying an expected type and any record, the validator SHALL produce a violation if and only if the field value cannot be interpreted as the expected type. For any value that is a valid representation of the expected type, no violation SHALL be produced.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6**

### Property 10: Cross-Field Condition Correctness

*For any* cross-field rule specifying an operator (`>=`, `<=`, `==`) and any record where both referenced fields are present, the validator SHALL produce a violation if and only if the field values do not satisfy the specified operator condition.

**Validates: Requirements 11.1, 11.2, 11.3, 11.5**

### Property 11: Console Report Contains Required Fields

*For any* `ValidationResult`, the console report output SHALL contain the input file name, total record count, total violation count, violation counts by severity, and the overall pass/fail status.

**Validates: Requirements 14.1, 14.2, 14.3**

---

## Error Handling

### Parsing Errors

| Condition | Behavior |
|-----------|----------|
| File not found | Return `ParseError` with file path and "file not found" message |
| File not readable (permissions) | Return `ParseError` with file path and OS error message |
| CSV missing header row | Return `ParseError` with descriptive message |
| CSV empty (header only) | Return `Dataset` with zero records; emit warning to stderr |
| JSON invalid syntax | Return `ParseError` with file path and `json.JSONDecodeError` message |
| JSON empty array | Return `Dataset` with zero records; emit warning to stderr |
| JSON top-level object | Wrap in single-element `Dataset`; no error |

### Rule Loading Errors

| Condition | Behavior |
|-----------|----------|
| File not found | Return `RuleLoadError` with source path |
| Invalid YAML/JSON syntax | Return `RuleLoadError` with source path and parse error |
| Missing required rule field (`name`, `type`, `field`) | Return `RuleLoadError` with rule name and missing field |
| Unrecognized `type` value | Return `RuleLoadError` with rule name and unrecognized type |
| Invalid `severity` value | Return `RuleLoadError` with rule name and invalid value |
| MCP unreachable | Return `RuleLoadError` with URI and HTTP/connection error |
| MCP credentials in CLI args | Return `RuleLoadError` immediately; do not connect |

### Validation Errors

| Condition | Behavior |
|-----------|----------|
| `numeric_range` rule with `min > max` | Return `RuleLoadError` at load time (caught in `rules/schema.py`) |
| `regex` rule with invalid pattern | Return `RuleLoadError` at load time |
| Field absent in record | Produce a `Violation` (not an exception) |
| Non-numeric value for numeric rule | Produce a `Violation` with "not numeric" message |

### Reporting Errors

| Condition | Behavior |
|-----------|----------|
| I/O error writing JSON/Markdown report | Log warning to stderr; do not raise; validation result is still returned |
| Output directory does not exist | Attempt to create it; if creation fails, log warning and skip file output |

### CLI Error Handling

The CLI catches `ParseError` and `RuleLoadError` at the top level, prints the `.message` field to stderr, and exits with code 1. Unexpected exceptions are allowed to propagate (Python's default traceback behavior).

---

## Testing Strategy

### Dual Testing Approach

Unit tests verify specific examples, edge cases, and error conditions for individual modules. Property tests verify universal correctness properties across randomly generated inputs. Both are required for comprehensive coverage.

### Unit Tests (`tests/unit/`)

Each module has a corresponding test file:

| Test File | Module Under Test |
|-----------|------------------|
| `test_csv_parser.py` | `parsers/csv_parser.py` |
| `test_json_parser.py` | `parsers/json_parser.py` |
| `test_yaml_loader.py` | `rules/yaml_loader.py` |
| `test_json_loader.py` | `rules/json_loader.py` |
| `test_rule_schema.py` | `rules/schema.py` |
| `test_required_field.py` | `validators/required_field.py` |
| `test_type_check.py` | `validators/type_check.py` |
| `test_regex_rule.py` | `validators/regex_rule.py` |
| `test_numeric_range.py` | `validators/numeric_range.py` |
| `test_uniqueness.py` | `validators/uniqueness.py` |
| `test_cross_field.py` | `validators/cross_field.py` |
| `test_console_reporter.py` | `reporters/console.py` |
| `test_json_reporter.py` | `reporters/json_reporter.py` |
| `test_markdown_reporter.py` | `reporters/markdown_reporter.py` |
| `test_models.py` | `models.py` |

Unit tests focus on:
- Correct output for valid inputs (happy path)
- Correct error output for each documented error condition
- Edge cases: empty datasets, single-record datasets, null field values, boundary numeric values

### Integration Tests (`tests/integration/`)

| Test File | Scenario |
|-----------|----------|
| `test_validate_csv_flow.py` | Full pipeline: CSV → rules → validate → all three reports |
| `test_validate_json_flow.py` | Full pipeline: JSON → rules → validate → all three reports |
| `test_cli_validate.py` | CLI `validate` command with real sample files; exit code verification |
| `test_cli_summarize.py` | CLI `summarize` command with a pre-generated JSON report |
| `test_mcp_integration.py` | MCP rule loading with a mock HTTP server (using `httpx` test transport) |
| `test_severity_threshold.py` | Pass/fail behavior across all three threshold levels |

### Property-Based Tests (`tests/unit/test_properties.py`)

All property tests use Hypothesis with `@settings(max_examples=100)`.

```python
# Feature: policy-driven-data-quality-validator, Property 1: JSON report round-trip
@given(validation_result_strategy())
@settings(max_examples=100)
def test_json_round_trip(result: ValidationResult) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 2: severity threshold pass/fail consistency
@given(validation_result_strategy(), severity_strategy())
@settings(max_examples=100)
def test_severity_threshold_consistency(result: ValidationResult, threshold: Severity) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 3: required field violation completeness
@given(dataset_strategy(), required_field_rule_strategy())
@settings(max_examples=100)
def test_required_field_completeness(dataset: Dataset, rule: Rule) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 4: numeric range boundary correctness
@given(numeric_range_rule_strategy(), numeric_record_strategy())
@settings(max_examples=100)
def test_numeric_range_boundaries(rule: Rule, record: Record) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 5: uniqueness violation symmetry
@given(dataset_with_duplicates_strategy(), uniqueness_rule_strategy())
@settings(max_examples=100)
def test_uniqueness_violation_symmetry(dataset: Dataset, rule: Rule) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 6: rule normalization equivalence
@given(rule_definitions_strategy())
@settings(max_examples=100)
def test_yaml_json_normalization_equivalence(rule_defs: list[dict]) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 7: violation severity inheritance
@given(rule_strategy(), record_strategy())
@settings(max_examples=100)
def test_violation_severity_inheritance(rule: Rule, record: Record) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 8: violation count consistency
@given(validation_result_strategy())
@settings(max_examples=100)
def test_violation_count_consistency(result: ValidationResult) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 9: type-check violation correctness
@given(type_check_rule_strategy(), record_with_typed_value_strategy())
@settings(max_examples=100)
def test_type_check_violation_correctness(rule: Rule, record: Record) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 10: cross-field condition correctness
@given(cross_field_rule_strategy(), record_with_two_fields_strategy())
@settings(max_examples=100)
def test_cross_field_condition_correctness(rule: Rule, record: Record) -> None: ...

# Feature: policy-driven-data-quality-validator, Property 11: console report contains required fields
@given(validation_result_strategy())
@settings(max_examples=100)
def test_console_report_required_fields(result: ValidationResult) -> None: ...
```

Hypothesis strategies are defined in `tests/conftest.py` and `tests/strategies.py` to be shared across test files.

### Test Markers

Tests are marked using pytest markers defined in `pyproject.toml`:

- `@pytest.mark.unit` — fast, isolated
- `@pytest.mark.integration` — may use filesystem or network mocks
- `@pytest.mark.property` — Hypothesis property tests
