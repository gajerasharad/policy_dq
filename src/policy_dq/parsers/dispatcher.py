"""
File-type dispatcher for policy-dq data parsers.

Detects the file extension of the given path and delegates to the appropriate
parser (CSV or JSON).  Unsupported extensions are returned as a
:class:`~policy_dq.models.ParseError` without touching the filesystem.
"""

from __future__ import annotations

from pathlib import Path

from policy_dq.models import Dataset, ParseError
from policy_dq.parsers.csv_parser import parse_csv
from policy_dq.parsers.json_parser import parse_json


def load_data(file_path: str) -> Dataset | ParseError:
    """Load a CSV or JSON file and return a :class:`Dataset`.

    Dispatches to :func:`~policy_dq.parsers.csv_parser.parse_csv` for
    ``.csv`` files and :func:`~policy_dq.parsers.json_parser.parse_json`
    for ``.json`` files.  Extension matching is case-insensitive.

    Args:
        file_path: Path to the data file to load.

    Returns:
        A :class:`~policy_dq.models.Dataset` on success, or a
        :class:`~policy_dq.models.ParseError` when the file cannot be
        loaded or the extension is not supported.

    Error conditions:
        - Unsupported extension → :class:`ParseError` with a descriptive
          message listing the supported extensions.
        - All other errors are propagated from the underlying parser.
    """
    suffix = Path(file_path).suffix.lower()

    if suffix == ".csv":
        return parse_csv(file_path)

    if suffix == ".json":
        return parse_json(file_path)

    return ParseError(
        file_path=file_path,
        message=(
            f"Unsupported file extension '{suffix}' for '{file_path}'. "
            "Supported extensions are: .csv, .json"
        ),
    )
