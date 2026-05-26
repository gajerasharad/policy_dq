"""
CLI entry point for policy-dq.

Two commands are exposed:

- ``policy-dq validate <input-file> --rules <source> [--output-dir <path>]
  [--severity-threshold <level>]``
- ``policy-dq summarize <report.json>``

The CLI is intentionally thin: it handles argument parsing and delegates all
business logic to the appropriate modules.  No validation, reporting, or
rule-loading logic lives here.

Requirements: 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7, 18.1, 18.2, 18.3
"""

from __future__ import annotations

import json
import sys
from typing import Any

import click

from policy_dq.models import (
    ParseError,
    RuleLoadError,
    Severity,
    ValidationResult,
    Violation,
    ViolationSummary,
)
from policy_dq.parsers.dispatcher import load_data
from policy_dq.reporters.console import print_console_report
from policy_dq.reporters.json_reporter import write_json_report
from policy_dq.reporters.markdown_reporter import write_markdown_report
from policy_dq.rules.loader import load_rules
from policy_dq.validators.engine import validate


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """policy-dq — validate structured data files against policy rules."""


# ---------------------------------------------------------------------------
# validate command
# ---------------------------------------------------------------------------


@cli.command("validate")
@click.argument("input_file")
@click.option(
    "--rules",
    "rules_source",
    required=True,
    help="Path to a YAML/JSON rules file or an MCP URI (mcp://).",
)
@click.option(
    "--output-dir",
    default=None,
    help="Directory to write JSON and Markdown reports into.",
)
@click.option(
    "--severity-threshold",
    default="error",
    show_default=True,
    type=click.Choice(["error", "warning", "info"], case_sensitive=False),
    help="Minimum severity level that causes validation to fail.",
)
def validate_command(
    input_file: str,
    rules_source: str,
    output_dir: str | None,
    severity_threshold: str,
) -> None:
    """Validate INPUT_FILE against the rules defined in --rules.

    Exits with code 0 when validation passes, 1 when it fails or an error
    occurs.

    Requirements: 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7
    """
    # ------------------------------------------------------------------
    # 1. Load rules
    # ------------------------------------------------------------------
    rules_result = load_rules(rules_source)
    if isinstance(rules_result, RuleLoadError):
        click.echo(rules_result.message, err=True)
        sys.exit(1)

    # ------------------------------------------------------------------
    # 2. Load data
    # ------------------------------------------------------------------
    data_result = load_data(input_file)
    if isinstance(data_result, ParseError):
        click.echo(data_result.message, err=True)
        sys.exit(1)

    # ------------------------------------------------------------------
    # 3. Validate
    # ------------------------------------------------------------------
    threshold = Severity(severity_threshold.lower())
    result = validate(data_result, rules_result, threshold, rule_source=rules_source)

    # ------------------------------------------------------------------
    # 4. Console report (always)
    # ------------------------------------------------------------------
    print_console_report(result)

    # ------------------------------------------------------------------
    # 5. File reports (only when --output-dir is provided)
    # ------------------------------------------------------------------
    if output_dir is not None:
        write_json_report(result, output_dir)
        write_markdown_report(result, output_dir)

    # ------------------------------------------------------------------
    # 6. Exit code
    # ------------------------------------------------------------------
    sys.exit(0 if result.passed else 1)


# ---------------------------------------------------------------------------
# summarize command
# ---------------------------------------------------------------------------


@cli.command("summarize")
@click.argument("report_file")
def summarize_command(report_file: str) -> None:
    """Re-display the console summary from a previously generated REPORT_FILE.

    REPORT_FILE must be a JSON report produced by the ``validate`` command.
    Exits with code 1 on file-not-found, invalid JSON, or missing fields.

    Requirements: 18.1, 18.2, 18.3
    """
    # ------------------------------------------------------------------
    # 1. Read the JSON report file
    # ------------------------------------------------------------------
    try:
        with open(report_file, encoding="utf-8") as fh:
            raw: Any = json.load(fh)
    except FileNotFoundError:
        click.echo(
            f"Error: Report file not found: '{report_file}'",
            err=True,
        )
        sys.exit(1)
    except PermissionError as exc:
        click.echo(
            f"Error: Cannot read report file '{report_file}': {exc}",
            err=True,
        )
        sys.exit(1)
    except json.JSONDecodeError as exc:
        click.echo(
            f"Error: '{report_file}' is not valid JSON: {exc}",
            err=True,
        )
        sys.exit(1)

    # ------------------------------------------------------------------
    # 2. Reconstruct ValidationResult from the parsed JSON
    # ------------------------------------------------------------------
    result = _parse_report(report_file, raw)
    if result is None:
        sys.exit(1)

    # ------------------------------------------------------------------
    # 3. Print console report
    # ------------------------------------------------------------------
    print_console_report(result)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_report(report_file: str, raw: Any) -> ValidationResult | None:
    """Reconstruct a :class:`ValidationResult` from a parsed JSON report dict.

    Prints a descriptive error to stderr and returns ``None`` when any
    required field is missing or has an unexpected type.

    Args:
        report_file: Path of the report file (used in error messages only).
        raw:         The parsed JSON object (expected to be a ``dict``).

    Returns:
        A :class:`ValidationResult` on success, or ``None`` on failure.
    """
    if not isinstance(raw, dict):
        click.echo(
            f"Error: '{report_file}' is not a valid policy-dq report "
            "(expected a JSON object at the top level).",
            err=True,
        )
        return None

    try:
        violations = _parse_violations(raw.get("violations", []))
        if violations is None:
            click.echo(
                f"Error: '{report_file}' has invalid 'violations' entries.",
                err=True,
            )
            return None

        result = ValidationResult(
            input_file=_require_str(raw, "input_file"),
            rule_source=_require_str(raw, "rule_source"),
            timestamp=_require_str(raw, "timestamp"),
            record_count=_require_int(raw, "record_count"),
            passed=_require_bool(raw, "passed"),
            severity_threshold=Severity(_require_str(raw, "severity_threshold")),
            violations=tuple(violations),
        )
    except _MissingFieldError as exc:
        click.echo(
            f"Error: '{report_file}' is missing required field: {exc.field}",
            err=True,
        )
        return None
    except _InvalidFieldError as exc:
        click.echo(
            f"Error: '{report_file}' has invalid value for field '{exc.field}': {exc.detail}",
            err=True,
        )
        return None
    except ValueError as exc:
        click.echo(
            f"Error: '{report_file}' contains an invalid value: {exc}",
            err=True,
        )
        return None

    return result


def _parse_violations(raw_violations: Any) -> list[Violation] | None:
    """Parse the ``violations`` array from a JSON report.

    Returns a list of :class:`Violation` objects, or ``None`` if any entry
    is malformed.
    """
    if not isinstance(raw_violations, list):
        return None

    violations: list[Violation] = []
    for item in raw_violations:
        if not isinstance(item, dict):
            return None
        try:
            violation = Violation(
                rule_name=_require_str(item, "rule_name"),
                field_name=item.get("field_name"),  # nullable
                record_index=item.get("record_index"),  # nullable
                severity=Severity(_require_str(item, "severity")),
                message=_require_str(item, "message"),
            )
        except (_MissingFieldError, _InvalidFieldError, ValueError):
            return None
        violations.append(violation)

    return violations


# ---------------------------------------------------------------------------
# Field extraction helpers
# ---------------------------------------------------------------------------


class _MissingFieldError(Exception):
    """Raised when a required field is absent from a JSON object."""

    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


class _InvalidFieldError(Exception):
    """Raised when a field has an unexpected type or value."""

    def __init__(self, field: str, detail: str) -> None:
        super().__init__(detail)
        self.field = field
        self.detail = detail


def _require_str(obj: dict[str, Any], key: str) -> str:
    """Return ``obj[key]`` as a ``str``, raising on absence or wrong type."""
    if key not in obj:
        raise _MissingFieldError(key)
    value = obj[key]
    if not isinstance(value, str):
        raise _InvalidFieldError(key, f"expected string, got {type(value).__name__}")
    return value


def _require_int(obj: dict[str, Any], key: str) -> int:
    """Return ``obj[key]`` as an ``int``, raising on absence or wrong type."""
    if key not in obj:
        raise _MissingFieldError(key)
    value = obj[key]
    if not isinstance(value, int) or isinstance(value, bool):
        raise _InvalidFieldError(key, f"expected integer, got {type(value).__name__}")
    return value


def _require_bool(obj: dict[str, Any], key: str) -> bool:
    """Return ``obj[key]`` as a ``bool``, raising on absence or wrong type."""
    if key not in obj:
        raise _MissingFieldError(key)
    value = obj[key]
    if not isinstance(value, bool):
        raise _InvalidFieldError(key, f"expected boolean, got {type(value).__name__}")
    return value
