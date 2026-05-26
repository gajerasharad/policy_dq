"""
Markdown reporter for policy-dq.

Writes a human-readable Markdown validation report to a specified output directory.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from policy_dq.models import ValidationResult, Violation


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _escape_md(value: str) -> str:
    """Escape pipe characters so they don't break Markdown table cells."""
    return value.replace("|", "\\|")


def _format_violation_row(v: Violation) -> str:
    """Return a Markdown table row for a single violation."""
    rule = _escape_md(v.rule_name)
    field = _escape_md(v.field_name) if v.field_name is not None else "—"
    record = str(v.record_index) if v.record_index is not None else "—"
    severity = v.severity.value
    message = _escape_md(v.message)
    return f"| {rule} | {field} | {record} | {severity} | {message} |"


def _build_output_path(result: ValidationResult, output_dir: str) -> Path:
    """Construct the output file path using the required naming convention.

    Pattern: ``{input_filename}_report_{timestamp}.md``

    The timestamp is taken directly from ``result.timestamp`` with characters
    that are invalid in filenames (``:``) replaced by ``-``.
    """
    input_filename = Path(result.input_file).stem
    safe_timestamp = result.timestamp.replace(":", "-")
    filename = f"{input_filename}_report_{safe_timestamp}.md"
    return Path(output_dir) / filename


def _build_report_content(result: ValidationResult) -> str:
    """Build the full Markdown report string from a ValidationResult."""
    summary = result.summary
    status = "PASSED ✅" if result.passed else "FAILED ❌"
    input_filename = os.path.basename(result.input_file)

    lines: list[str] = []

    # Title
    lines.append("# Validation Report")
    lines.append("")

    # Summary section
    lines.append("## Summary")
    lines.append("")
    lines.append(f"| Field | Value |")
    lines.append(f"|-------|-------|")
    lines.append(f"| Input File | {_escape_md(input_filename)} |")
    lines.append(f"| Rule Source | {_escape_md(result.rule_source)} |")
    lines.append(f"| Timestamp | {result.timestamp} |")
    lines.append(f"| Record Count | {result.record_count} |")
    lines.append(f"| Status | {status} |")
    lines.append(f"| Errors | {summary.error_count} |")
    lines.append(f"| Warnings | {summary.warning_count} |")
    lines.append(f"| Info | {summary.info_count} |")
    lines.append(f"| Total Violations | {summary.total} |")
    lines.append("")

    # Violations section — always present (even for zero-record datasets)
    lines.append("## Violations")
    lines.append("")

    if not result.violations:
        lines.append("All records passed validation.")
    else:
        lines.append("| Rule | Field | Record | Severity | Message |")
        lines.append("|------|-------|--------|----------|---------|")
        for violation in result.violations:
            lines.append(_format_violation_row(violation))

    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def write_markdown_report(result: ValidationResult, output_dir: str) -> None:
    """Write a Markdown validation report to *output_dir*.

    The report file is named ``{input_filename}_report_{timestamp}.md``.

    The report contains:
    - A summary section with input file, rule source, timestamp, record count,
      pass/fail status, and violation counts by severity.
    - A violations table (Rule, Field, Record, Severity, Message) when violations
      are present, or an "All records passed" message when there are none.
    - The violations table header is always included even for zero-record datasets.

    If *output_dir* does not exist, this function attempts to create it.
    Any I/O error (directory creation failure, write failure, permission
    error) is logged as a warning to stderr and the function returns
    without raising, so the validation workflow is never interrupted.

    Args:
        result:     The validation result to serialize.
        output_dir: Filesystem path of the directory to write the report into.
    """
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as exc:
        print(
            f"WARNING: Could not create output directory '{output_dir}': {exc}",
            file=sys.stderr,
        )
        return

    output_path = _build_output_path(result, output_dir)

    try:
        content = _build_report_content(result)
        with open(output_path, "w", encoding="utf-8") as fh:
            fh.write(content)
    except OSError as exc:
        print(
            f"WARNING: Could not write Markdown report to '{output_path}': {exc}",
            file=sys.stderr,
        )
