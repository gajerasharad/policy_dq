"""
JSON reporter for policy-dq.

Writes a machine-readable JSON validation report to a specified output directory.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from policy_dq.models import ValidationResult, Violation


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _violation_to_dict(v: Violation) -> dict[str, object]:
    """Serialize a single :class:`~policy_dq.models.Violation` to a dict."""
    return {
        "rule_name": v.rule_name,
        "field_name": v.field_name,
        "record_index": v.record_index,
        "severity": v.severity.value,
        "message": v.message,
    }


def _result_to_dict(result: ValidationResult) -> dict[str, object]:
    """Serialize a :class:`~policy_dq.models.ValidationResult` to a dict.

    Follows the JSON schema defined in the design document.
    """
    summary = result.summary
    return {
        "input_file": result.input_file,
        "rule_source": result.rule_source,
        "timestamp": result.timestamp,
        "record_count": result.record_count,
        "passed": result.passed,
        "severity_threshold": result.severity_threshold.value,
        "summary": {
            "error_count": summary.error_count,
            "warning_count": summary.warning_count,
            "info_count": summary.info_count,
            "total": summary.total,
        },
        "violations": [_violation_to_dict(v) for v in result.violations],
    }


def _build_output_path(result: ValidationResult, output_dir: str) -> Path:
    """Construct the output file path using the required naming convention.

    Pattern: ``{input_filename}_report_{timestamp}.json``

    The timestamp is taken directly from ``result.timestamp`` with characters
    that are invalid in filenames (``:``) replaced by ``-``.
    """
    input_filename = Path(result.input_file).stem
    # Replace colons (from ISO 8601 time component) with hyphens for
    # cross-platform filename safety.
    safe_timestamp = result.timestamp.replace(":", "-")
    filename = f"{input_filename}_report_{safe_timestamp}.json"
    return Path(output_dir) / filename


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def write_json_report(result: ValidationResult, output_dir: str) -> None:
    """Write a JSON validation report to *output_dir*.

    The report file is named ``{input_filename}_report_{timestamp}.json``.
    The full :class:`~policy_dq.models.ValidationResult` is serialized
    according to the JSON schema defined in the design document.

    If *output_dir* does not exist, this function attempts to create it.
    Any I/O error (directory creation failure, write failure, permission
    error) is logged as a warning to stderr and the function returns
    without raising, so the validation workflow is never interrupted.

    Args:
        result:     The validation result to serialize.
        output_dir: Filesystem path of the directory to write the report into.
    """
    # Attempt to create the output directory if it does not exist.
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
        payload = _result_to_dict(result)
        with open(output_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
    except OSError as exc:
        print(
            f"WARNING: Could not write JSON report to '{output_path}': {exc}",
            file=sys.stderr,
        )
