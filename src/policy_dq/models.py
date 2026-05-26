"""
Shared data models for policy-dq.

This module is the single source of truth for all types used across parsers,
validators, reporters, and rule loaders.  No business logic lives here.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from enum import Enum
from typing import Any, TypeAlias


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class Severity(str, Enum):
    """Violation severity level.

    Inherits from ``str`` so values serialise naturally to JSON without a
    custom encoder (e.g. ``json.dumps(Severity.ERROR)`` → ``'"error"'``).
    """

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


#: Numeric ordering used for severity-threshold comparisons.
#: INFO < WARNING < ERROR
SEVERITY_ORDER: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.WARNING: 1,
    Severity.ERROR: 2,
}


class RuleType(str, Enum):
    """Discriminator that selects the validator module for a rule.

    Inherits from ``str`` for the same JSON-serialisation reason as
    :class:`Severity`.
    """

    REQUIRED_FIELD = "required_field"
    TYPE_CHECK = "type_check"
    REGEX = "regex"
    NUMERIC_RANGE = "numeric_range"
    UNIQUENESS = "uniqueness"
    CROSS_FIELD = "cross_field"


# ---------------------------------------------------------------------------
# Type aliases
# ---------------------------------------------------------------------------

#: Type-specific rule parameters.  Each validator documents the keys it reads.
RuleParams: TypeAlias = dict[str, Any]


# ---------------------------------------------------------------------------
# Rule model
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    """A single named policy check.

    Attributes:
        name:     Unique rule identifier (used in violation messages).
        type:     Discriminator that selects the validator module.
        field:    Target field name.  ``None`` for cross-field rules where
                  ``field_a`` / ``field_b`` are stored in ``params``.
        severity: Severity level assigned to every violation this rule raises.
        params:   Rule-type-specific configuration (see design doc for keys).
    """

    name: str
    type: RuleType
    field: str | None
    severity: Severity = Severity.ERROR
    params: RuleParams = dc_field(default_factory=dict)


# ---------------------------------------------------------------------------
# Dataset models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Field:
    """A single named attribute within a :class:`Record`.

    Attributes:
        name:  Field name as it appears in the source file header.
        value: Raw value as loaded from the file (may be ``None``).
    """

    name: str
    value: Any


@dataclass(frozen=True)
class Record:
    """A single row (CSV) or object (JSON array element) within a dataset.

    Attributes:
        index:  0-based position in the dataset.
        fields: Mapping of field name → raw value.
    """

    index: int
    fields: dict[str, Any]

    def get(self, field_name: str) -> Any | None:
        """Return the value for *field_name*, or ``None`` if absent."""
        return self.fields.get(field_name)

    def has_field(self, field_name: str) -> bool:
        """Return ``True`` if *field_name* is present in this record."""
        return field_name in self.fields


@dataclass(frozen=True)
class Dataset:
    """An in-memory collection of records loaded from an input file.

    Attributes:
        source_file: Original file path (used in reports and error messages).
        records:     Immutable sequence of :class:`Record` objects.
    """

    source_file: str
    records: tuple[Record, ...]

    @property
    def record_count(self) -> int:
        """Total number of records in this dataset."""
        return len(self.records)


# ---------------------------------------------------------------------------
# Validation result models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Violation:
    """A single rule failure for a specific record and field.

    Attributes:
        rule_name:    Name of the rule that produced this violation.
        field_name:   Name of the offending field, or ``None`` for
                      dataset-level violations.
        record_index: 0-based index of the offending record, or ``None`` for
                      dataset-level violations.
        severity:     Inherited directly from the rule (no override permitted).
        message:      Human-readable description of the failure.
    """

    rule_name: str
    field_name: str | None
    record_index: int | None
    severity: Severity
    message: str


@dataclass(frozen=True)
class ViolationSummary:
    """Violation counts grouped by severity level.

    Attributes:
        error_count:   Number of :attr:`Severity.ERROR` violations.
        warning_count: Number of :attr:`Severity.WARNING` violations.
        info_count:    Number of :attr:`Severity.INFO` violations.
    """

    error_count: int
    warning_count: int
    info_count: int

    @property
    def total(self) -> int:
        """Sum of all violation counts across every severity level."""
        return self.error_count + self.warning_count + self.info_count


@dataclass(frozen=True)
class ValidationResult:
    """The complete outcome of validating a :class:`Dataset` against a rule set.

    Attributes:
        input_file:         Path of the validated data file.
        rule_source:        Path or URI of the rule source.
        timestamp:          ISO 8601 UTC timestamp of when validation ran.
        record_count:       Total number of records that were evaluated.
        violations:         Immutable sequence of all :class:`Violation` objects
                            produced during validation.
        severity_threshold: The threshold used to determine pass/fail.
        passed:             ``True`` iff no violation has severity at or above
                            *severity_threshold*.
    """

    input_file: str
    rule_source: str
    timestamp: str
    record_count: int
    violations: tuple[Violation, ...]
    severity_threshold: Severity
    passed: bool

    @property
    def summary(self) -> ViolationSummary:
        """Return violation counts grouped by severity."""
        return ViolationSummary(
            error_count=sum(
                1 for v in self.violations if v.severity == Severity.ERROR
            ),
            warning_count=sum(
                1 for v in self.violations if v.severity == Severity.WARNING
            ),
            info_count=sum(
                1 for v in self.violations if v.severity == Severity.INFO
            ),
        )


# ---------------------------------------------------------------------------
# Error types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ParseError:
    """Returned by parsers when a data file cannot be loaded.

    Attributes:
        file_path: Path of the file that could not be parsed.
        message:   Human-readable description of the failure.
    """

    file_path: str
    message: str


@dataclass(frozen=True)
class RuleLoadError:
    """Returned by rule loaders when rules cannot be loaded or validated.

    Attributes:
        source:    File path or MCP URI of the rule source.
        message:   Human-readable description of the failure.
        rule_name: Name of the specific rule that caused the error, if known.
    """

    source: str
    message: str
    rule_name: str | None = None
