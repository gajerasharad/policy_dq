"""
Unit tests for rules/yaml_loader.py.

Covers:
- Valid YAML file → list of raw rule dicts returned
- File not found → RuleLoadError with file path
- Invalid YAML syntax → RuleLoadError with file path and parse error
- Empty YAML file → empty list returned
- YAML file with non-list top-level value → RuleLoadError
"""

from __future__ import annotations

import pytest

from policy_dq.models import RuleLoadError
from policy_dq.rules.yaml_loader import load_yaml_rules


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write(tmp_path, filename: str, content: str) -> str:
    """Write *content* to *filename* inside *tmp_path* and return the path."""
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return str(p)


# ---------------------------------------------------------------------------
# Happy-path tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_valid_yaml_returns_list_of_dicts(tmp_path):
    """A well-formed YAML file with a list of rules returns a list of dicts."""
    content = """\
- name: check_age
  type: numeric_range
  field: age
  severity: error
  params:
    min: 0
    max: 120
- name: check_name
  type: required_field
  field: name
"""
    path = _write(tmp_path, "rules.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, list)
    assert len(result) == 2
    assert result[0]["name"] == "check_age"
    assert result[0]["type"] == "numeric_range"
    assert result[1]["name"] == "check_name"
    assert result[1]["type"] == "required_field"


@pytest.mark.unit
def test_valid_yaml_preserves_all_fields(tmp_path):
    """All fields in a rule dict are preserved exactly as parsed."""
    content = """\
- name: email_format
  type: regex
  field: email
  severity: warning
  params:
    pattern: "^[^@]+@[^@]+$"
"""
    path = _write(tmp_path, "rules.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, list)
    rule = result[0]
    assert rule["name"] == "email_format"
    assert rule["severity"] == "warning"
    assert rule["params"]["pattern"] == "^[^@]+@[^@]+$"


@pytest.mark.unit
def test_empty_yaml_file_returns_empty_list(tmp_path):
    """An empty YAML file (or one containing only whitespace) returns []."""
    path = _write(tmp_path, "empty.yaml", "")
    result = load_yaml_rules(path)

    assert result == []


@pytest.mark.unit
def test_yaml_with_empty_list_returns_empty_list(tmp_path):
    """A YAML file containing an explicit empty list returns []."""
    path = _write(tmp_path, "empty_list.yaml", "[]\n")
    result = load_yaml_rules(path)

    assert result == []


@pytest.mark.unit
def test_single_rule_yaml(tmp_path):
    """A YAML file with a single rule returns a one-element list."""
    content = """\
- name: id_required
  type: required_field
  field: id
"""
    path = _write(tmp_path, "single.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["name"] == "id_required"


# ---------------------------------------------------------------------------
# File-not-found tests (Req 3.3)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_file_not_found_returns_rule_load_error(tmp_path):
    """A non-existent file path returns a RuleLoadError."""
    missing = str(tmp_path / "does_not_exist.yaml")
    result = load_yaml_rules(missing)

    assert isinstance(result, RuleLoadError)
    assert missing in result.source
    assert missing in result.message


@pytest.mark.unit
def test_file_not_found_error_contains_path(tmp_path):
    """The RuleLoadError source field equals the provided file path."""
    missing = str(tmp_path / "no_such_file.yaml")
    result = load_yaml_rules(missing)

    assert isinstance(result, RuleLoadError)
    assert result.source == missing


# ---------------------------------------------------------------------------
# Invalid YAML syntax tests (Req 3.4)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_invalid_yaml_syntax_returns_rule_load_error(tmp_path):
    """A file with invalid YAML syntax returns a RuleLoadError."""
    # Tabs are not allowed as indentation in YAML
    content = "- name: bad\n\ttype: required_field\n"
    path = _write(tmp_path, "bad_syntax.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path


@pytest.mark.unit
def test_invalid_yaml_error_message_contains_path(tmp_path):
    """The RuleLoadError message for invalid YAML includes the file path."""
    content = ": this is not valid yaml: [\n"
    path = _write(tmp_path, "invalid.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, RuleLoadError)
    assert path in result.message


@pytest.mark.unit
def test_invalid_yaml_error_message_contains_parse_detail(tmp_path):
    """The RuleLoadError message for invalid YAML includes parse error detail."""
    content = "key: [unclosed bracket\n"
    path = _write(tmp_path, "unclosed.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, RuleLoadError)
    # The message should contain something beyond just the path
    assert len(result.message) > len(path)


# ---------------------------------------------------------------------------
# Non-list top-level value tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_yaml_with_top_level_dict_returns_rule_load_error(tmp_path):
    """A YAML file whose top-level value is a dict (not a list) returns RuleLoadError."""
    content = "name: single_rule\ntype: required_field\nfield: id\n"
    path = _write(tmp_path, "dict_root.yaml", content)
    result = load_yaml_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path


@pytest.mark.unit
def test_yaml_with_top_level_scalar_returns_rule_load_error(tmp_path):
    """A YAML file whose top-level value is a scalar returns RuleLoadError."""
    path = _write(tmp_path, "scalar.yaml", "just a string\n")
    result = load_yaml_rules(path)

    assert isinstance(result, RuleLoadError)
    assert result.source == path
