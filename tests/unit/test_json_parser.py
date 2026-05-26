"""
Unit tests for parsers/json_parser.py.

Covers requirements 2.1 – 2.5:
  2.1  Top-level array → Dataset with one Record per element.
  2.2  Top-level object → single-element Dataset.
  2.3  Invalid JSON syntax → ParseError with file path and error detail.
  2.4  File not found → ParseError with file path.
  2.5  Empty array → Dataset with zero Records + warning to stderr.
"""

from __future__ import annotations

import json
import os
import textwrap

import pytest

from policy_dq.models import Dataset, ParseError, Record
from policy_dq.parsers.json_parser import parse_json


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write(tmp_path, filename: str, content: str) -> str:
    """Write *content* to *filename* inside *tmp_path* and return the path."""
    p = tmp_path / filename
    p.write_text(content, encoding="utf-8")
    return str(p)


# ---------------------------------------------------------------------------
# Requirement 2.1 — top-level array
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_array_returns_dataset(tmp_path: os.PathLike) -> None:
    """A JSON array produces a Dataset with one Record per element."""
    data = [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]
    path = _write(tmp_path, "data.json", json.dumps(data))

    result = parse_json(path)

    assert isinstance(result, Dataset)
    assert result.source_file == path
    assert result.record_count == 2


@pytest.mark.unit
def test_array_record_indices(tmp_path: os.PathLike) -> None:
    """Records in an array-based Dataset carry 0-based indices."""
    data = [{"x": 10}, {"x": 20}, {"x": 30}]
    path = _write(tmp_path, "data.json", json.dumps(data))

    result = parse_json(path)
    assert isinstance(result, Dataset)

    indices = [r.index for r in result.records]
    assert indices == [0, 1, 2]


@pytest.mark.unit
def test_array_record_fields(tmp_path: os.PathLike) -> None:
    """Each Record's fields dict matches the corresponding JSON object."""
    data = [{"a": 1, "b": "hello"}, {"a": 2, "b": "world"}]
    path = _write(tmp_path, "data.json", json.dumps(data))

    result = parse_json(path)
    assert isinstance(result, Dataset)

    assert result.records[0].fields == {"a": 1, "b": "hello"}
    assert result.records[1].fields == {"a": 2, "b": "world"}


@pytest.mark.unit
def test_single_element_array(tmp_path: os.PathLike) -> None:
    """A one-element array produces a Dataset with exactly one Record."""
    path = _write(tmp_path, "data.json", json.dumps([{"key": "value"}]))

    result = parse_json(path)
    assert isinstance(result, Dataset)
    assert result.record_count == 1
    assert result.records[0].fields == {"key": "value"}


# ---------------------------------------------------------------------------
# Requirement 2.2 — top-level object
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_object_wrapped_in_single_element_dataset(tmp_path: os.PathLike) -> None:
    """A top-level JSON object is wrapped in a single-element Dataset."""
    data = {"id": 42, "status": "active"}
    path = _write(tmp_path, "obj.json", json.dumps(data))

    result = parse_json(path)

    assert isinstance(result, Dataset)
    assert result.record_count == 1
    assert result.records[0].index == 0
    assert result.records[0].fields == {"id": 42, "status": "active"}


@pytest.mark.unit
def test_object_source_file_preserved(tmp_path: os.PathLike) -> None:
    """source_file on the Dataset matches the provided path for object input."""
    path = _write(tmp_path, "obj.json", json.dumps({"k": "v"}))

    result = parse_json(path)
    assert isinstance(result, Dataset)
    assert result.source_file == path


# ---------------------------------------------------------------------------
# Requirement 2.3 — invalid JSON syntax
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_invalid_json_returns_parse_error(tmp_path: os.PathLike) -> None:
    """Invalid JSON syntax returns a ParseError."""
    path = _write(tmp_path, "bad.json", "{not valid json}")

    result = parse_json(path)

    assert isinstance(result, ParseError)
    assert result.file_path == path


@pytest.mark.unit
def test_invalid_json_error_message_contains_path(tmp_path: os.PathLike) -> None:
    """The ParseError message for invalid JSON includes the file path."""
    path = _write(tmp_path, "bad.json", "<<<")

    result = parse_json(path)
    assert isinstance(result, ParseError)
    assert path in result.message


@pytest.mark.unit
def test_invalid_json_error_message_contains_detail(tmp_path: os.PathLike) -> None:
    """The ParseError message for invalid JSON includes parse error detail."""
    path = _write(tmp_path, "bad.json", "{key: no_quotes}")

    result = parse_json(path)
    assert isinstance(result, ParseError)
    # The message should contain something beyond just the path
    assert len(result.message) > len(path)


@pytest.mark.unit
def test_truncated_json_returns_parse_error(tmp_path: os.PathLike) -> None:
    """A truncated JSON file (incomplete structure) returns a ParseError."""
    path = _write(tmp_path, "truncated.json", '[{"id": 1},')

    result = parse_json(path)
    assert isinstance(result, ParseError)


# ---------------------------------------------------------------------------
# Requirement 2.4 — file not found
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_missing_file_returns_parse_error(tmp_path: os.PathLike) -> None:
    """A non-existent file path returns a ParseError."""
    path = str(tmp_path / "does_not_exist.json")

    result = parse_json(path)

    assert isinstance(result, ParseError)
    assert result.file_path == path


@pytest.mark.unit
def test_missing_file_error_message_contains_path(tmp_path: os.PathLike) -> None:
    """The ParseError message for a missing file includes the file path."""
    path = str(tmp_path / "ghost.json")

    result = parse_json(path)
    assert isinstance(result, ParseError)
    assert path in result.message


@pytest.mark.unit
def test_missing_file_not_treated_as_empty_dataset(tmp_path: os.PathLike) -> None:
    """A missing file must NOT silently return an empty Dataset."""
    path = str(tmp_path / "missing.json")

    result = parse_json(path)
    assert not isinstance(result, Dataset)


# ---------------------------------------------------------------------------
# Requirement 2.5 — empty array
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_empty_array_returns_dataset_with_zero_records(tmp_path: os.PathLike) -> None:
    """An empty JSON array returns a Dataset with zero Records."""
    path = _write(tmp_path, "empty.json", "[]")

    result = parse_json(path)

    assert isinstance(result, Dataset)
    assert result.record_count == 0
    assert result.records == ()


@pytest.mark.unit
def test_empty_array_emits_warning_to_stderr(
    tmp_path: os.PathLike, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty JSON array emits a warning to stderr."""
    path = _write(tmp_path, "empty.json", "[]")

    parse_json(path)

    captured = capsys.readouterr()
    assert "Warning" in captured.err or "warning" in captured.err.lower()


@pytest.mark.unit
def test_empty_array_warning_contains_file_path(
    tmp_path: os.PathLike, capsys: pytest.CaptureFixture[str]
) -> None:
    """The stderr warning for an empty array includes the file path."""
    path = _write(tmp_path, "empty.json", "[]")

    parse_json(path)

    captured = capsys.readouterr()
    assert path in captured.err


@pytest.mark.unit
def test_empty_array_source_file_preserved(tmp_path: os.PathLike) -> None:
    """source_file on the Dataset is set correctly even for an empty array."""
    path = _write(tmp_path, "empty.json", "[]")

    result = parse_json(path)
    assert isinstance(result, Dataset)
    assert result.source_file == path


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_nested_values_preserved(tmp_path: os.PathLike) -> None:
    """Nested JSON values (lists, dicts) are preserved as-is in fields."""
    data = [{"tags": ["a", "b"], "meta": {"k": 1}}]
    path = _write(tmp_path, "nested.json", json.dumps(data))

    result = parse_json(path)
    assert isinstance(result, Dataset)
    assert result.records[0].fields["tags"] == ["a", "b"]
    assert result.records[0].fields["meta"] == {"k": 1}


@pytest.mark.unit
def test_null_field_values_preserved(tmp_path: os.PathLike) -> None:
    """Null JSON values are preserved as Python None in Record fields."""
    data = [{"id": 1, "value": None}]
    path = _write(tmp_path, "nulls.json", json.dumps(data))

    result = parse_json(path)
    assert isinstance(result, Dataset)
    assert result.records[0].fields["value"] is None


@pytest.mark.unit
def test_unicode_content(tmp_path: os.PathLike) -> None:
    """JSON files with Unicode content are parsed correctly."""
    data = [{"name": "Ünïcödé", "emoji": "🎉"}]
    path = _write(tmp_path, "unicode.json", json.dumps(data, ensure_ascii=False))

    result = parse_json(path)
    assert isinstance(result, Dataset)
    assert result.records[0].fields["name"] == "Ünïcödé"
    assert result.records[0].fields["emoji"] == "🎉"
