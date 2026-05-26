"""
policy_dq — Public Python API.

Exposes the four top-level functions that form the complete validation pipeline:

    from policy_dq import load_rules, load_data, validate, generate_reports

Usage example::

    from policy_dq import load_rules, load_data, validate, generate_reports

    rules = load_rules("rules.yaml")
    dataset = load_data("data.csv")
    result = validate(dataset, rules)
    generate_reports(result, output_dir="reports/")

Requirements: 19.1, 19.2, 19.3, 19.4, 19.5, 19.6, 19.7
"""

from __future__ import annotations

from policy_dq.models import ValidationResult
from policy_dq.parsers.dispatcher import load_data
from policy_dq.reporters.json_reporter import write_json_report
from policy_dq.reporters.markdown_reporter import write_markdown_report
from policy_dq.rules.loader import load_rules
from policy_dq.validators.engine import validate

__all__ = [
    "load_rules",
    "load_data",
    "validate",
    "generate_reports",
]


def generate_reports(result: ValidationResult, output_dir: str) -> None:
    """Write JSON and Markdown validation reports to *output_dir*.

    Calls :func:`~policy_dq.reporters.json_reporter.write_json_report` and
    :func:`~policy_dq.reporters.markdown_reporter.write_markdown_report` in
    sequence.  Both reporters handle I/O errors gracefully (logging a warning
    to stderr) so this function never raises on report-writing failures.

    Args:
        result:     The :class:`~policy_dq.models.ValidationResult` to report on.
        output_dir: Filesystem path of the directory to write reports into.
                    Created automatically if it does not exist.

    Requirements: 19.4, 19.5, 19.6, 19.7
    """
    write_json_report(result, output_dir)
    write_markdown_report(result, output_dir)
