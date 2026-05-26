"""
YAML rule loader for policy-dq.

Reads a YAML rules file and returns a list of raw rule dicts, or a
RuleLoadError if the file cannot be loaded or parsed.  Schema validation
and Rule object construction are handled by ``rules/schema.py``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
import yaml.scanner
import yaml.parser

from policy_dq.models import RuleLoadError


def load_yaml_rules(file_path: str) -> list[dict[str, Any]] | RuleLoadError:
    """Load a YAML rules file and return a list of raw rule dicts.

    The returned dicts are unvalidated; callers should pass them to
    ``rules/schema.py`` for schema validation and ``Rule`` construction.

    Args:
        file_path: Path to the YAML rules file to load.

    Returns:
        A ``list[dict]`` of raw rule definitions on success, or a
        :class:`~policy_dq.models.RuleLoadError` describing the failure.

    Error conditions:
        - File not found → ``RuleLoadError`` with the file path.
        - Invalid YAML syntax → ``RuleLoadError`` with the file path and
          the parse error message.
    """
    path = Path(file_path)

    # --- File-not-found check (Req 3.3) -------------------------------------
    if not path.exists():
        return RuleLoadError(
            source=file_path,
            message=f"Rules file not found: '{file_path}'",
        )

    # --- Open and parse (Req 3.1, 3.4) -------------------------------------
    try:
        with path.open(encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
    except (yaml.scanner.ScannerError, yaml.parser.ParserError) as exc:
        return RuleLoadError(
            source=file_path,
            message=f"Invalid YAML syntax in '{file_path}': {exc}",
        )
    except OSError as exc:
        return RuleLoadError(
            source=file_path,
            message=f"OS error reading '{file_path}': {exc.strerror}",
        )

    # yaml.safe_load returns None for an empty file; normalise to empty list.
    if raw is None:
        raw = []

    if not isinstance(raw, list):
        return RuleLoadError(
            source=file_path,
            message=(
                f"Expected a YAML list of rule definitions in '{file_path}', "
                f"got {type(raw).__name__}."
            ),
        )

    return raw  # type: ignore[return-value]
