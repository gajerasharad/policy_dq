"""
Unit tests for rules/json_loader.py.

Covers requirements 4.1, 4.3, 4.4:
  4.1  Valid JSON rules file → list of raw rule dicts.
  4.3  File not found → RuleLoadError identifying the file path.
  4.4  Invalid JSON syntax → RuleLoadError identifying the file path and parse error.
"""

from __future__ import annotations

import json
import os

import pytest

from policy_dq.models import RuleLoadError
from policy_dq.rules.json_loader import load_json_rules


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write(tmp_path, filename: str, content: str) -> str:
    """Write *content* to *filename* inside *tmp_path* and return the path."""
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return str(p)


# ---------------------------------------------------------------------------
# Requirement 4.1 — valid JSON rules file
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_valid_rules_returns_list(tmp_path: os.PathLike) -> None:
    """A valid JSON rules file returns a list of raw rule dicts."""
    rules = [
        {"name": "check_id", "type": "required_field", "field": "id"},
        {"name": "check_age", "type": "numeric_range", "field": "age", "params": {"min": 0}},
    ]
    path = _write(tmp_path, "rules.json", json.dumps(rules))

    result = load_json_rules(path)

    assert isinstance(result, list)
    assert len(result) == 2


@pytest.mark.unit
def test_valid_rules_preserves_content(tmp_path: os.PathLike) -> None:
    """The returned list contains the exact dicts from the JSON file."""
    rules = [
        {"name": "check_name", "type": "required_field", "field": "name", "severity": "error"},
    ]
    path = _write(tmp_path, "rules.json", json.dumps(rules))

    result = load_json_rules(path)

    assert isinstance(result, list)
    assert result[0]["name"] == "check_name"
    assert result[0]["type"] == "required_field"
    assert result[0]["field"] == "name"
    assert result[0]["severity"] == "error"


@pytest.mark.unit
def test_empty_rules_list_returns_empty_list(tmp_path: os.PathLike) -> None:
    """An empty JSON array returns an empty list (not an error)."""
    path = _write(tmp_path, "empty_rules.json", "[]")

    result = load_json_rules(path)

    assert isinstance(result, list)
    assert result == []


@pytest.mark.unit
def test_single_rule_returns_single_element_list(tmp_path: os.PathLike) -> None:
    """A JSON array with one rule returns a list with exactly one element."""
    rules = [{"name": "only_rule", "type": "required_field", "field": "id"}]
    path = _write(tmp_path, "single.json", json.dumps(rules))

    result = load_json_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["name"] == "only_rule"


@pytest.mark.unit
def test_all_rule_types_preserved(tmp_path: os.PathLike) -> None:
    """Rules of all supported types are returned without modification."""
    rules = [
        {"name": "r1", "type": "required_field", "field": "f"},
        {"name": "r2", "type": "type_check", "field": "f", "params": {"expected_type": "string"}},
        {"name": "r3", "type": "regex", "field": "f", "params": {"pattern": ".*"}},
        {"name": "r4", "type": "numeric_range", "field": "f", "params": {"min": 0, "max": 100}},
        {"name": "r5", "type": "uniqueness", "field": "f"},
        {"name": "r6", "type": "cross_field", "field": None,
         "params": {"field_a": "a", "field_b": "b", "operator": ">="}},
    ]
    path = _write(tmp_path, "all_types.json", json.dumps(rules))

    result = load_json_rules(path)

    assert isinstance(result, list)
    assert len(result) == 6
    types = [r["type"] for r in result]
    assert types == [
        "required_field", "type_check", "regex",
        "numeric_range", "uniqueness", "cross_field",
    ]


# ---------------------------------------------------------------------------
# Requirement 4.3 — file not found
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_missing_file_returns_rule_load_error(tmp_path: os.PathLike) -> None:
    """A non-existent file path returns a RuleLoadError."""
    path = str(tmp_path / "does_not_exist.json")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_missing_file_error_source_is_file_path(tmp_path: os.PathLike) -> None:
    """The RuleLoadError.source for a missing file is the file path."""
    path = str(tmp_path / "ghost.json")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path


@pytest.mark.unit
def test_missing_file_error_message_contains_path(tmp_path: os.PathLike) -> None:
    """The RuleLoadError message for a missing file includes the file path."""
    path = str(tmp_path / "missing.json")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    assert path in result.message


@pytest.mark.unit
def test_missing_file_rule_name_is_none(tmp_path: os.PathLike) -> None:
    """The RuleLoadError.rule_name for a missing file is None (not rule-specific)."""
    path = str(tmp_path / "missing.json")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.rule_name is None


# ---------------------------------------------------------------------------
# Requirement 4.4 — invalid JSON syntax
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_invalid_json_returns_rule_load_error(tmp_path: os.PathLike) -> None:
    """Invalid JSON syntax returns a RuleLoadError."""
    path = _write(tmp_path, "bad.json", "{not valid json}")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_invalid_json_error_source_is_file_path(tmp_path: os.PathLike) -> None:
    """The RuleLoadError.source for invalid JSON is the file path."""
    path = _write(tmp_path, "bad.json", "<<<")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path


@pytest.mark.unit
def test_invalid_json_error_message_contains_path(tmp_path: os.PathLike) -> None:
    """The RuleLoadError message for invalid JSON includes the file path."""
    path = _write(tmp_path, "bad.json", "{key: no_quotes}")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    assert path in result.message


@pytest.mark.unit
def test_invalid_json_error_message_contains_parse_detail(tmp_path: os.PathLike) -> None:
    """The RuleLoadError message for invalid JSON includes parse error detail."""
    path = _write(tmp_path, "bad.json", "[1, 2,")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    # Message should contain more than just the path
    assert len(result.message) > len(path)


@pytest.mark.unit
def test_truncated_json_returns_rule_load_error(tmp_path: os.PathLike) -> None:
    """A truncated JSON file returns a RuleLoadError."""
    path = _write(tmp_path, "truncated.json", '[{"name": "r1"},')

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_invalid_json_rule_name_is_none(tmp_path: os.PathLike) -> None:
    """The RuleLoadError.rule_name for invalid JSON is None (not rule-specific)."""
    path = _write(tmp_path, "bad.json", "not json at all")

    result = load_json_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.rule_name is None
