"""
Unit tests for parsers/csv_parser.py.

Covers all acceptance criteria from Requirement 1:
  1.1 – valid CSV → Dataset with correct Records
  1.2 – missing header row → ParseError
  1.3 – file not found → ParseError (not empty Dataset)
  1.4 – header-only (zero data rows) → empty Dataset + stderr warning
  1.5 – UTF-8 encoding support
  1.6 – file-not-found is NOT treated as empty Dataset
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from policy_dq.models import Dataset, ParseError
from policy_dq.parsers.csv_parser import parse_csv


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def write_file(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.write_text(content, encoding=encoding)


# ---------------------------------------------------------------------------
# Requirement 1.1 – valid CSV file
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_valid_csv_returns_dataset(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "name,age\nAlice,30\nBob,25\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.source_file == str(csv_file)
    assert result.record_count == 2


@pytest.mark.unit
def test_valid_csv_record_fields(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "id,value\n1,foo\n2,bar\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    first = result.records[0]
    assert first.index == 0
    assert first.fields == {"id": "1", "value": "foo"}

    second = result.records[1]
    assert second.index == 1
    assert second.fields == {"id": "2", "value": "bar"}


@pytest.mark.unit
def test_valid_csv_field_names_from_header(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "col_a,col_b,col_c\n1,2,3\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert set(result.records[0].fields.keys()) == {"col_a", "col_b", "col_c"}


@pytest.mark.unit
def test_valid_csv_single_row(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "x\n42\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 1
    assert result.records[0].fields == {"x": "42"}


# ---------------------------------------------------------------------------
# Requirement 1.2 – missing header row (completely empty file)
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_empty_file_returns_parse_error(tmp_path: Path) -> None:
    csv_file = tmp_path / "empty.csv"
    write_file(csv_file, "")

    result = parse_csv(str(csv_file))

    assert isinstance(result, ParseError)
    assert result.file_path == str(csv_file)
    assert "header" in result.message.lower() or "empty" in result.message.lower()


# ---------------------------------------------------------------------------
# Requirement 1.3 & 1.6 – file not found → ParseError, NOT empty Dataset
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_missing_file_returns_parse_error(tmp_path: Path) -> None:
    missing = str(tmp_path / "nonexistent.csv")

    result = parse_csv(missing)

    assert isinstance(result, ParseError)
    assert result.file_path == missing


@pytest.mark.unit
def test_missing_file_message_contains_path(tmp_path: Path) -> None:
    missing = str(tmp_path / "nonexistent.csv")

    result = parse_csv(missing)

    assert isinstance(result, ParseError)
    assert missing in result.message


@pytest.mark.unit
def test_missing_file_is_not_empty_dataset(tmp_path: Path) -> None:
    """Req 1.6: a missing file must never be silently treated as empty."""
    missing = str(tmp_path / "ghost.csv")

    result = parse_csv(missing)

    assert not isinstance(result, Dataset), (
        "A missing file must return ParseError, not an empty Dataset"
    )


# ---------------------------------------------------------------------------
# Requirement 1.4 – header-only file → empty Dataset + warning
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_header_only_returns_empty_dataset(tmp_path: Path) -> None:
    csv_file = tmp_path / "header_only.csv"
    write_file(csv_file, "name,age\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 0


@pytest.mark.unit
def test_header_only_emits_warning_to_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    csv_file = tmp_path / "header_only.csv"
    write_file(csv_file, "name,age\n")

    parse_csv(str(csv_file))

    captured = capsys.readouterr()
    assert "warning" in captured.err.lower() or "Warning" in captured.err


# ---------------------------------------------------------------------------
# Requirement 1.5 – UTF-8 encoding support
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_utf8_values_are_preserved(tmp_path: Path) -> None:
    csv_file = tmp_path / "utf8.csv"
    write_file(csv_file, "name,city\nÅsa,Göteborg\nJosé,São Paulo\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.record_count == 2
    assert result.records[0].fields["name"] == "Åsa"
    assert result.records[0].fields["city"] == "Göteborg"
    assert result.records[1].fields["name"] == "José"


@pytest.mark.unit
def test_utf8_header_names_are_preserved(tmp_path: Path) -> None:
    csv_file = tmp_path / "utf8_headers.csv"
    write_file(csv_file, "名前,年齢\n太郎,25\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert "名前" in result.records[0].fields
    assert result.records[0].fields["名前"] == "太郎"


# ---------------------------------------------------------------------------
# Unreadable file (permissions) – skipped on Windows where chmod is limited
# ---------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.skipif(sys.platform == "win32", reason="chmod not reliable on Windows")
def test_unreadable_file_returns_parse_error(tmp_path: Path) -> None:
    csv_file = tmp_path / "locked.csv"
    write_file(csv_file, "a,b\n1,2\n")
    csv_file.chmod(0o000)

    try:
        result = parse_csv(str(csv_file))
        assert isinstance(result, ParseError)
        assert result.file_path == str(csv_file)
    finally:
        csv_file.chmod(0o644)  # restore so tmp_path cleanup works


# ---------------------------------------------------------------------------
# Additional edge cases
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_dataset_records_are_immutable_tuple(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "x\n1\n2\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert isinstance(result.records, tuple)


@pytest.mark.unit
def test_record_indices_are_zero_based(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "v\na\nb\nc\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    for expected_idx, record in enumerate(result.records):
        assert record.index == expected_idx


@pytest.mark.unit
def test_source_file_path_preserved(tmp_path: Path) -> None:
    csv_file = tmp_path / "data.csv"
    write_file(csv_file, "k\nv\n")

    result = parse_csv(str(csv_file))

    assert isinstance(result, Dataset)
    assert result.source_file == str(csv_file)
