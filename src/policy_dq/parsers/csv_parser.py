"""
CSV parser for policy-dq.

Reads a CSV file and returns a Dataset, or a ParseError if the file cannot
be loaded.  All values are stored as raw strings (the validator layer is
responsible for type coercion).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

from policy_dq.models import Dataset, ParseError, Record


def parse_csv(file_path: str) -> Dataset | ParseError:
    """Load a CSV file and return a Dataset.

    Each data row becomes a :class:`~policy_dq.models.Record` whose
    ``fields`` dict maps column header names to raw string values.
    Row indices are 0-based.

    Args:
        file_path: Path to the CSV file to parse.

    Returns:
        A :class:`~policy_dq.models.Dataset` on success, or a
        :class:`~policy_dq.models.ParseError` describing the failure.

    Error conditions:
        - File not found → ``ParseError`` (never treated as empty dataset).
        - Permission / OS error → ``ParseError`` with the OS error message.
        - Empty file (no rows at all) → ``ParseError`` (no header to read).
        - Header-only file (zero data rows) → ``Dataset`` with zero records
          and a warning emitted to *stderr*.
        - UTF-8 decoding error → ``ParseError``.
    """
    path = Path(file_path)

    # --- File-not-found check (Req 1.3, 1.6) --------------------------------
    if not path.exists():
        return ParseError(
            file_path=file_path,
            message=f"File not found: '{file_path}'",
        )

    # --- Open and parse (Req 1.1, 1.2, 1.4, 1.5) ---------------------------
    try:
        with path.open(encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)

            # DictReader.fieldnames triggers the first read; if the file is
            # completely empty (no bytes at all) fieldnames will be None.
            fieldnames = reader.fieldnames
            if not fieldnames:
                return ParseError(
                    file_path=file_path,
                    message=(
                        f"CSV file '{file_path}' is missing a header row "
                        "or is completely empty."
                    ),
                )

            records: list[Record] = []
            for index, row in enumerate(reader):
                # csv.DictReader yields OrderedDict / dict; values are str|None
                fields: dict[str, Any] = dict(row)
                records.append(Record(index=index, fields=fields))

    except PermissionError as exc:
        return ParseError(
            file_path=file_path,
            message=f"Permission denied reading '{file_path}': {exc.strerror}",
        )
    except OSError as exc:
        return ParseError(
            file_path=file_path,
            message=f"OS error reading '{file_path}': {exc.strerror}",
        )
    except UnicodeDecodeError as exc:
        return ParseError(
            file_path=file_path,
            message=(
                f"UTF-8 decoding error in '{file_path}': {exc.reason} "
                f"at position {exc.start}-{exc.end}."
            ),
        )

    # --- Empty dataset warning (Req 1.4) ------------------------------------
    if not records:
        print(
            f"Warning: CSV file '{file_path}' contains a header row but no "
            "data rows.  Returning an empty Dataset.",
            file=sys.stderr,
        )

    return Dataset(
        source_file=file_path,
        records=tuple(records),
    )
