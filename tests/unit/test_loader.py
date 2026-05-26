"""
Unit tests for rules/loader.py.

Covers requirements 3.1, 3.5, 4.1, 4.5, 5.1, 5.3, 19.1:
  3.1  YAML source → list[Rule] returned.
  3.5  YAML rules normalized into Rule objects.
  4.1  JSON source → list[Rule] returned.
  4.5  JSON rules normalized into Rule objects.
  5.1  MCP URI dispatched to MCP client.
  5.3  MCP rules normalized into Rule objects.
  19.1 Unsupported source → RuleLoadError with descriptive message.
"""

from __future__ import annotations

import json
import os
from typing import Any
from unittest.mock import patch

import pytest
import yaml

from policy_dq.models import Rule, RuleLoadError, RuleType, Severity
from policy_dq.rules.loader import load_rules


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write(tmp_path: Any, filename: str, content: str) -> str:
    """Write *content* to *filename* inside *tmp_path* and return the path."""
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return str(p)


_MINIMAL_RULE: dict[str, Any] = {
    "name": "check_id",
    "type": "required_field",
    "field": "id",
}

_MINIMAL_RULE_YAML = """\
- name: check_id
  type: required_field
  field: id
"""


# ---------------------------------------------------------------------------
# YAML dispatch (Requirements 3.1, 3.5)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_yaml_extension_dispatches_to_yaml_loader(tmp_path: os.PathLike) -> None:
    """A .yaml file path is dispatched to the YAML loader and returns list[Rule]."""
    path = _write(tmp_path, "rules.yaml", _MINIMAL_RULE_YAML)

    result = load_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1
    assert isinstance(result[0], Rule)


@pytest.mark.unit
def test_yml_extension_dispatches_to_yaml_loader(tmp_path: os.PathLike) -> None:
    """A .yml file path is also dispatched to the YAML loader."""
    path = _write(tmp_path, "rules.yml", _MINIMAL_RULE_YAML)

    result = load_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1
    assert isinstance(result[0], Rule)


@pytest.mark.unit
def test_yaml_rule_fields_normalized_correctly(tmp_path: os.PathLike) -> None:
    """YAML rules are normalized into Rule objects with correct field values."""
    content = """\
- name: age_range
  type: numeric_range
  field: age
  severity: warning
  min: 0
  max: 120
"""
    path = _write(tmp_path, "rules.yaml", content)

    result = load_rules(path)

    assert isinstance(result, list)
    rule = result[0]
    assert isinstance(rule, Rule)
    assert rule.name == "age_range"
    assert rule.type == RuleType.NUMERIC_RANGE
    assert rule.field == "age"
    assert rule.severity == Severity.WARNING


@pytest.mark.unit
def test_yaml_missing_file_propagates_error(tmp_path: os.PathLike) -> None:
    """A missing .yaml file returns a RuleLoadError (propagated from yaml_loader)."""
    path = str(tmp_path / "nonexistent.yaml")

    result = load_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path


@pytest.mark.unit
def test_yaml_invalid_syntax_propagates_error(tmp_path: os.PathLike) -> None:
    """Invalid YAML syntax returns a RuleLoadError (propagated from yaml_loader)."""
    path = _write(tmp_path, "bad.yaml", "- name: bad\n\ttype: broken\n")

    result = load_rules(path)

    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_yaml_schema_error_propagates_error(tmp_path: os.PathLike) -> None:
    """A YAML rule with a schema error returns a RuleLoadError."""
    content = """\
- name: broken_rule
  type: unknown_type
  field: id
"""
    path = _write(tmp_path, "bad_schema.yaml", content)

    result = load_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.rule_name == "broken_rule"


@pytest.mark.unit
def test_yaml_extension_case_insensitive(tmp_path: os.PathLike) -> None:
    """Extension matching is case-insensitive (.YAML, .YML are accepted)."""
    path = _write(tmp_path, "rules.YAML", _MINIMAL_RULE_YAML)

    result = load_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1


# ---------------------------------------------------------------------------
# JSON dispatch (Requirements 4.1, 4.5)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_json_extension_dispatches_to_json_loader(tmp_path: os.PathLike) -> None:
    """A .json file path is dispatched to the JSON loader and returns list[Rule]."""
    path = _write(tmp_path, "rules.json", json.dumps([_MINIMAL_RULE]))

    result = load_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1
    assert isinstance(result[0], Rule)


@pytest.mark.unit
def test_json_rule_fields_normalized_correctly(tmp_path: os.PathLike) -> None:
    """JSON rules are normalized into Rule objects with correct field values."""
    rules = [
        {
            "name": "email_format",
            "type": "regex",
            "field": "email",
            "severity": "error",
            "pattern": "^[^@]+@[^@]+$",
        }
    ]
    path = _write(tmp_path, "rules.json", json.dumps(rules))

    result = load_rules(path)

    assert isinstance(result, list)
    rule = result[0]
    assert isinstance(rule, Rule)
    assert rule.name == "email_format"
    assert rule.type == RuleType.REGEX
    assert rule.field == "email"
    assert rule.severity == Severity.ERROR


@pytest.mark.unit
def test_json_missing_file_propagates_error(tmp_path: os.PathLike) -> None:
    """A missing .json file returns a RuleLoadError (propagated from json_loader)."""
    path = str(tmp_path / "nonexistent.json")

    result = load_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path


@pytest.mark.unit
def test_json_invalid_syntax_propagates_error(tmp_path: os.PathLike) -> None:
    """Invalid JSON syntax returns a RuleLoadError (propagated from json_loader)."""
    path = _write(tmp_path, "bad.json", "{not valid json}")

    result = load_rules(path)

    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_json_schema_error_propagates_error(tmp_path: os.PathLike) -> None:
    """A JSON rule with a schema error returns a RuleLoadError."""
    rules = [{"name": "bad_rule", "type": "invalid_type", "field": "x"}]
    path = _write(tmp_path, "bad_schema.json", json.dumps(rules))

    result = load_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.rule_name == "bad_rule"


@pytest.mark.unit
def test_json_extension_case_insensitive(tmp_path: os.PathLike) -> None:
    """Extension matching is case-insensitive (.JSON is accepted)."""
    path = _write(tmp_path, "rules.JSON", json.dumps([_MINIMAL_RULE]))

    result = load_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1


# ---------------------------------------------------------------------------
# MCP dispatch (Requirements 5.1, 5.3)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_mcp_uri_dispatches_to_mcp_client() -> None:
    """An mcp:// URI is dispatched to fetch_rules_from_mcp."""
    import types

    raw_rules = [_MINIMAL_RULE]
    mock_module = types.ModuleType("policy_dq.mcp.client")
    mock_module.fetch_rules_from_mcp = lambda uri: raw_rules  # type: ignore[attr-defined]

    with patch.dict("sys.modules", {"policy_dq.mcp.client": mock_module}):
        result = load_rules("mcp://example.com/rules")

    assert isinstance(result, list)
    assert len(result) == 1
    assert isinstance(result[0], Rule)


@pytest.mark.unit
def test_mcp_rules_normalized_into_rule_objects() -> None:
    """Rules fetched from MCP are normalized into typed Rule objects."""
    import types

    raw_rules = [
        {
            "name": "uniqueness_check",
            "type": "uniqueness",
            "field": "customer_id",
            "severity": "error",
        }
    ]
    mock_module = types.ModuleType("policy_dq.mcp.client")
    mock_module.fetch_rules_from_mcp = lambda uri: raw_rules  # type: ignore[attr-defined]

    with patch.dict("sys.modules", {"policy_dq.mcp.client": mock_module}):
        result = load_rules("mcp://host/rules")

    assert isinstance(result, list)
    rule = result[0]
    assert isinstance(rule, Rule)
    assert rule.name == "uniqueness_check"
    assert rule.type == RuleType.UNIQUENESS
    assert rule.field == "customer_id"


@pytest.mark.unit
def test_mcp_client_error_propagated() -> None:
    """A RuleLoadError from fetch_rules_from_mcp is propagated immediately."""
    import types

    error = RuleLoadError(source="mcp://host/rules", message="Connection refused")
    mock_module = types.ModuleType("policy_dq.mcp.client")
    mock_module.fetch_rules_from_mcp = lambda uri: error  # type: ignore[attr-defined]

    with patch.dict("sys.modules", {"policy_dq.mcp.client": mock_module}):
        result = load_rules("mcp://host/rules")

    assert isinstance(result, RuleLoadError)
    assert result.message == "Connection refused"


@pytest.mark.unit
def test_mcp_import_error_returns_rule_load_error() -> None:
    """If the MCP client module cannot be imported, a RuleLoadError is returned."""
    uri = "mcp://host/rules"

    with patch.dict("sys.modules", {"policy_dq.mcp.client": None}):
        result = load_rules(uri)

    assert isinstance(result, RuleLoadError)
    assert result.source == uri
    assert "MCP" in result.message or "mcp" in result.message.lower()


# ---------------------------------------------------------------------------
# Unsupported source (Requirement 19.1)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_unsupported_extension_returns_rule_load_error() -> None:
    """A source with an unsupported extension returns a RuleLoadError."""
    result = load_rules("rules.toml")

    assert isinstance(result, RuleLoadError)
    assert result.source == "rules.toml"


@pytest.mark.unit
def test_unsupported_source_message_is_descriptive() -> None:
    """The RuleLoadError message for an unsupported source is descriptive."""
    result = load_rules("rules.xml")

    assert isinstance(result, RuleLoadError)
    assert "rules.xml" in result.message
    # Message should mention supported formats
    assert any(fmt in result.message for fmt in [".yaml", ".yml", ".json", "mcp://"])


@pytest.mark.unit
def test_bare_filename_no_extension_returns_rule_load_error() -> None:
    """A source with no extension returns a RuleLoadError."""
    result = load_rules("rules")

    assert isinstance(result, RuleLoadError)
    assert result.source == "rules"


@pytest.mark.unit
def test_empty_string_source_returns_rule_load_error() -> None:
    """An empty string source returns a RuleLoadError."""
    result = load_rules("")

    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_http_uri_returns_rule_load_error() -> None:
    """An http:// URI (not mcp://) returns a RuleLoadError."""
    result = load_rules("http://example.com/rules.yaml")

    # Note: this ends in .yaml so it will be dispatched to yaml_loader,
    # which will fail with a file-not-found error — still a RuleLoadError.
    assert isinstance(result, RuleLoadError)


@pytest.mark.unit
def test_unsupported_source_rule_name_is_none() -> None:
    """The RuleLoadError.rule_name for an unsupported source is None."""
    result = load_rules("rules.csv")

    assert isinstance(result, RuleLoadError)
    assert result.rule_name is None


# ---------------------------------------------------------------------------
# Cross-format normalization equivalence (Requirement 3.5, 4.5, 5.3)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_yaml_and_json_produce_identical_rules(tmp_path: os.PathLike) -> None:
    """The same rule definitions loaded from YAML and JSON produce identical Rule objects."""
    rule_defs = [
        {"name": "check_id", "type": "required_field", "field": "id", "severity": "error"},
        {"name": "check_age", "type": "numeric_range", "field": "age", "min": 0, "max": 100},
    ]

    yaml_content = yaml.dump(rule_defs)
    json_content = json.dumps(rule_defs)

    yaml_path = _write(tmp_path, "rules.yaml", yaml_content)
    json_path = _write(tmp_path, "rules.json", json_content)

    yaml_rules = load_rules(yaml_path)
    json_rules = load_rules(json_path)

    assert isinstance(yaml_rules, list)
    assert isinstance(json_rules, list)
    assert len(yaml_rules) == len(json_rules)

    for yaml_rule, json_rule in zip(yaml_rules, json_rules):
        assert yaml_rule.name == json_rule.name
        assert yaml_rule.type == json_rule.type
        assert yaml_rule.field == json_rule.field
        assert yaml_rule.severity == json_rule.severity
