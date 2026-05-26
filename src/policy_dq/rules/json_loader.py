"""
JSON rule file loader.

Reads a JSON rules file and returns a list of raw rule dicts, or a
:class:`~policy_dq.models.RuleLoadError` when the file cannot be loaded.

The raw dicts are intentionally unvalidated here — schema validation and
normalization into :class:`~policy_dq.models.Rule` objects is handled by
``rules/schema.py``.
"""

from __future__ import annotations

import json

from policy_dq.models import RuleLoadError


def load_json_rules(file_path: str) -> list[dict] | RuleLoadError:
    """Load raw rule definitions from a JSON file.

    Args:
        file_path: Path to the JSON rules file to load.

    Returns:
        A ``list[dict]`` of raw rule definitions on success, or a
        :class:`RuleLoadError` when the file cannot be found or contains
        invalid JSON syntax.
    """
    try:
        with open(file_path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        return RuleLoadError(
            source=file_path,
            message=f"Rules file not found: {file_path}",
        )
    except json.JSONDecodeError as exc:
        return RuleLoadError(
            source=file_path,
            message=f"Invalid JSON in rules file '{file_path}': {exc}",
        )

    return list(raw)
