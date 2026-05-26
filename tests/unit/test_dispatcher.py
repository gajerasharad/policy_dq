"""
Unit tests for parsers/dispatcher.py.

Covers:
  - .csv extension dispatches to parse_csv
  - .json extension dispatches to parse_json
  - Extension matching is case-insensitive (.CSV, .JSON, .Csv, etc.)
  - Unsupported extensions return ParseError with a descriptive message
  - No-extension paths return ParseError
  - Requirements: 1.1, 2.1, 19.2
"""

from __future__ import annotations

from pathlib import Path

import pytest

from policy_dq.models import Dataset, ParseError
from policy_dq.parsers.dispatcher import load_data


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def write_file(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.write_text(content, encoding=encoding)


# ---------------------------------------------------------------------------
# CSV dispatch (Req 1.1)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_csv_extension_returns_dataset(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "name,age\nAlice,30\n")

    result = load_data(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 1
    assert result.records[0].fields == {"name": "Alice", "age": "30"}


@pytest.mark.unit
def test_csv_extension_uppercase_dispatches_correctly(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.CSV"
    write_file(csv_file, "x\n1\n")

    result = load_data(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 1


@pytest.mark.unit
def test_csv_extension_mixed_case_dispatches_correctly(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.Csv"
    write_file(csv_file, "col\nval\n")

    result = load_data(str(csv_file))

    assert isinstance(result, Dataset)


@pytest.mark.unit
def test_csv_file_not_found_returns_parse_error(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing.csv")

    result = load_data(missing)

    assert isinstance(result, ParseError)
    assert result.file_path == missing


# ---------------------------------------------------------------------------
# JSON dispatch (Req 2.1)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_json_extension_returns_dataset(tmp_path: Path) -> None:
    json_file = tmp_path / "data.json"
    write_file(json_file, '[{"id": 1, "name": "Alice"}]')

    result = load_data(str(json_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 1
    assert result.records[0].fields["name"] == "Alice"


@pytest.mark.unit
def test_json_extension_uppercase_dispatches_correctly(tmp_path: Path) -> None:
    json_file = tmp_path / "data.JSON"
    write_file(json_file, '[{"k": "v"}]')

    result = load_data(str(json_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 1


@pytest.mark.unit
def test_json_extension_mixed_case_dispatches_correctly(tmp_path: Path) -> None:
    json_file = tmp_path / "data.Json"
    write_file(json_file, '[{"a": 1}]')

    result = load_data(str(json_file))

    assert isinstance(result, Dataset)


@pytest.mark.unit
def test_json_file_not_found_returns_parse_error(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing.json")

    result = load_data(missing)

    assert isinstance(result, ParseError)
    assert result.file_path == missing


# ---------------------------------------------------------------------------
# Unsupported extensions (Req 19.2)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_unsupported_extension_returns_parse_error(tmp_path: Path) -> None:
    txt_file = tmp_path / "data.txt"
    write_file(txt_file, "some content")

    result = load_data(str(txt_file))

    assert isinstance(result, ParseError)
    assert result.file_path == str(txt_file)


@pytest.mark.unit
def test_unsupported_extension_message_is_descriptive(tmp_path: Path) -> None:
    xlsx_file = tmp_path / "data.xlsx"
    write_file(xlsx_file, "binary content")

    result = load_data(str(xlsx_file))

    assert isinstance(result, ParseError)
    # Message should mention the bad extension and the supported ones
    assert ".xlsx" in result.message or "xlsx" in result.message.lower()
    assert ".csv" in result.message
    assert ".json" in result.message


@pytest.mark.unit
def test_no_extension_returns_parse_error(tmp_path: Path) -> None:
    no_ext_file = tmp_path / "datafile"
    write_file(no_ext_file, "content")

    result = load_data(str(no_ext_file))

    assert isinstance(result, ParseError)
    assert result.file_path == str(no_ext_file)


@pytest.mark.unit
def test_xml_extension_returns_parse_error(tmp_path: Path) -> None:
    xml_file = tmp_path / "data.xml"
    write_file(xml_file, "<root/>")

    result = load_data(str(xml_file))

    assert isinstance(result, ParseError)


@pytest.mark.unit
def test_unsupported_extension_does_not_read_file() -> None:
    """ParseError for unsupported extension should be returned without
    requiring the file to exist on disk."""
    result = load_data("/nonexistent/path/to/data.parquet")

    assert isinstance(result, ParseError)
    assert result.file_path == "/nonexistent/path/to/data.parquet"


# ---------------------------------------------------------------------------
# Source file path is preserved in Dataset (Req 19.2)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_source_file_path_preserved_for_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "records.csv"
    write_file(csv_file, "k\nv\n")

    result = load_data(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.source_file == str(csv_file)


@pytest.mark.unit
def test_source_file_path_preserved_for_json(tmp_path: Path) -> None:
    json_file = tmp_path / "records.json"
    write_file(json_file, '[{"k": "v"}]')

    result = load_data(str(json_file))

    assert isinstance(result, Dataset)
    assert result.source_file == str(json_file)
