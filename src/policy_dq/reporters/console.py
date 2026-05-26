"""
Console reporter for policy-dq.

Prints a human-readable validation summary to stdout.
"""

from __future__ import annotations

import os

from policy_dq.models import ValidationResult, Violation


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

_SEP = "-" * 60
_WIDE_SEP = "=" * 60


def _format_violation(v: Violation) -> str:
    """Return a single-line string describing one violation."""
    field = v.field_name if v.field_name is not None else "(dataset-level)"
    record = str(v.record_index) if v.record_index is not None else "(dataset-level)"
    return (
        f"  [{v.severity.upper()}] Rule: {v.rule_name} | "
        f"Field: {field} | Record: {record} | {v.message}"
    )


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def print_console_report(result: ValidationResult) -> None:
    """Print a human-readable validation summary to stdout.

    Outputs:
    - Input file name
    - Total record count
    - Total violation count and counts by severity
    - Overall pass/fail status
    - Each violation's rule name, field name, record index, severity, and message
    - "All records passed" message when there are no violations

    Handles zero-record datasets that still have violations (e.g. dataset-level
    rules such as uniqueness applied to an empty dataset).

    Args:
        result: The :class:`~policy_dq.models.ValidationResult` to report on.
    """
    summary = result.summary
    input_filename = os.path.basename(result.input_file)

    print(_WIDE_SEP)
    print("VALIDATION REPORT")
    print(_WIDE_SEP)
    print(f"Input file   : {input_filename}")
    print(f"Records      : {result.record_count}")
    print(f"Violations   : {summary.total}")
    print(
        f"  Errors     : {summary.error_count}"
        f"  Warnings   : {summary.warning_count}"
        f"  Info       : {summary.info_count}"
    )
    status = "PASSED" if result.passed else "FAILED"
    print(f"Status       : {status}")
    print(_SEP)

    if not result.violations:
        print("All records passed validation.")
    else:
        print(f"Violations ({summary.total}):")
        for violation in result.violations:
            print(_format_violation(violation))

    print(_WIDE_SEP)
