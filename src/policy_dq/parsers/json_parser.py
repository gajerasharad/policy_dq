"""
JSON data file parser.

Reads a JSON file and returns a :class:`~policy_dq.models.Dataset` or a
:class:`~policy_dq.models.ParseError` when the file cannot be loaded.

Supported top-level structures:

* **Array** — each element becomes a :class:`~policy_dq.models.Record`.
* **Object** — wrapped in a single-element :class:`~policy_dq.models.Dataset`.

An empty array is valid but emits a warning to *stderr*.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from policy_dq.models import Dataset, ParseError, Record


def parse_json(file_path: str) -> Dataset | ParseError:
    """Parse a JSON file and return a :class:`Dataset` or a :class:`ParseError`.

    Args:
        file_path: Path to the JSON file to parse.

    Returns:
        A :class:`Dataset` on success, or a :class:`ParseError` when the file
        cannot be found or contains invalid JSON.
    """
    try:
        with open(file_path, encoding="utf-8") as fh:
            raw: Any = json.load(fh)
    except FileNotFoundError:
        return ParseError(
            file_path=file_path,
            message=f"File not found: {file_path}",
        )
    except json.JSONDecodeError as exc:
        return ParseError(
            file_path=file_path,
            message=f"Invalid JSON in '{file_path}': {exc}",
        )

    if isinstance(raw, list):
        return _dataset_from_array(file_path, raw)

    # Top-level object — wrap in a single-element dataset.
    record = Record(index=0, fields=dict(raw))
    return Dataset(source_file=file_path, records=(record,))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _dataset_from_array(file_path: str, items: list[Any]) -> Dataset:
    """Convert a JSON array into a :class:`Dataset`.

    Emits a warning to *stderr* when *items* is empty.
    """
    if not items:
        print(
            f"Warning: '{file_path}' contains an empty JSON array — "
            "the resulting Dataset has zero records.",
            file=sys.stderr,
        )
        return Dataset(source_file=file_path, records=())

    records: tuple[Record, ...] = tuple(
        Record(index=i, fields=dict(item) if isinstance(item, dict) else {"value": item})
        for i, item in enumerate(items)
    )
    return Dataset(source_file=file_path, records=records)
