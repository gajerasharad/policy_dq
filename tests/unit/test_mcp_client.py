"""
Unit tests for src/policy_dq/mcp/client.py

Tests cover:
- Successful rule fetch (happy path)
- HTTP 4xx / 5xx errors → RuleLoadError
- Connection / timeout errors → RuleLoadError
- Non-JSON response → RuleLoadError
- Non-list JSON response → RuleLoadError
- Credential detection in sys.argv → RuleLoadError (no network call)
- mcp:// URI → https:// URL conversion
- mcp+http:// URI → http:// URL conversion
"""

from __future__ import annotations

import sys
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from policy_dq.mcp.client import (
    _check_for_cli_credentials,
    _mcp_uri_to_http_url,
    fetch_rules_from_mcp,
)
from policy_dq.models import RuleLoadError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SAMPLE_URI = "mcp://rules.example.com/api/v1/rules"
_SAMPLE_RULES: list[dict[str, Any]] = [
    {"name": "rule_1", "type": "required_field", "field": "id"},
    {"name": "rule_2", "type": "type_check", "field": "age", "params": {"expected_type": "integer"}},
]


def _make_response(
    status_code: int = 200,
    json_body: Any = None,
    text_body: str | None = None,
) -> httpx.Response:
    """Build a minimal httpx.Response for use in tests."""
    if json_body is not None:
        import json
        content = json.dumps(json_body).encode()
        headers = {"content-type": "application/json"}
    else:
        content = (text_body or "").encode()
        headers = {"content-type": "text/plain"}

    return httpx.Response(
        status_code=status_code,
        content=content,
        headers=headers,
        request=httpx.Request("GET", "https://rules.example.com/api/v1/rules"),
    )


# ---------------------------------------------------------------------------
# URI conversion tests
# ---------------------------------------------------------------------------


class TestMcpUriToHttpUrl:
    def test_mcp_scheme_converts_to_https(self) -> None:
        assert _mcp_uri_to_http_url("mcp://host/path") == "https://host/path"

    def test_mcp_plus_http_converts_to_http(self) -> None:
        assert _mcp_uri_to_http_url("mcp+http://host/path") == "http://host/path"

    def test_mcp_with_port_and_path(self) -> None:
        result = _mcp_uri_to_http_url("mcp://host:8080/api/v1/rules")
        assert result == "https://host:8080/api/v1/rules"

    def test_mcp_plus_http_with_port(self) -> None:
        result = _mcp_uri_to_http_url("mcp+http://localhost:9000/rules")
        assert result == "http://localhost:9000/rules"


# ---------------------------------------------------------------------------
# CLI credential detection tests
# ---------------------------------------------------------------------------


class TestCheckForCliCredentials:
    def test_clean_argv_returns_none(self) -> None:
        with patch.object(sys, "argv", ["policy-dq", "validate", "data.csv"]):
            assert _check_for_cli_credentials(_SAMPLE_URI) is None

    @pytest.mark.parametrize(
        "flag",
        [
            "--api-key",
            "--api-key=mykey",
            "--token",
            "--token=abc123",
            "--password",
            "--password=secret",
            "--secret",
            "--secret=value",
        ],
    )
    def test_credential_flag_returns_error(self, flag: str) -> None:
        with patch.object(sys, "argv", ["policy-dq", flag]):
            result = _check_for_cli_credentials(_SAMPLE_URI)
            assert isinstance(result, RuleLoadError)
            assert result.source == _SAMPLE_URI
            # Error message must NOT contain the actual flag value
            assert "mykey" not in result.message
            assert "abc123" not in result.message
            assert "secret" not in result.message.lower() or "--secret" in result.message

    def test_credential_flag_case_insensitive(self) -> None:
        with patch.object(sys, "argv", ["policy-dq", "--API-KEY=value"]):
            result = _check_for_cli_credentials(_SAMPLE_URI)
            assert isinstance(result, RuleLoadError)

    def test_unrelated_flag_returns_none(self) -> None:
        with patch.object(sys, "argv", ["policy-dq", "--rules", "rules.yaml"]):
            assert _check_for_cli_credentials(_SAMPLE_URI) is None


# ---------------------------------------------------------------------------
# fetch_rules_from_mcp — happy path
# ---------------------------------------------------------------------------


class TestFetchRulesFromMcpSuccess:
    def test_returns_list_of_dicts_on_success(self) -> None:
        mock_response = _make_response(200, json_body=_SAMPLE_RULES)

        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert result == _SAMPLE_RULES

    def test_passes_auth_headers(self) -> None:
        mock_response = _make_response(200, json_body=_SAMPLE_RULES)

        with patch("httpx.Client") as mock_client_cls, \
             patch("policy_dq.mcp.client.get_mcp_credentials", return_value={"Authorization": "Bearer testkey"}):
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response

            with patch.object(sys, "argv", ["policy-dq"]):
                fetch_rules_from_mcp(_SAMPLE_URI)

            call_kwargs = mock_client.get.call_args
            assert call_kwargs.kwargs.get("headers") == {"Authorization": "Bearer testkey"}

    def test_empty_list_response_is_valid(self) -> None:
        mock_response = _make_response(200, json_body=[])

        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert result == []


# ---------------------------------------------------------------------------
# fetch_rules_from_mcp — HTTP errors
# ---------------------------------------------------------------------------


class TestFetchRulesFromMcpHttpErrors:
    @pytest.mark.parametrize("status_code", [400, 401, 403, 404, 500, 503])
    def test_http_error_returns_rule_load_error(self, status_code: int) -> None:
        error_response = _make_response(status_code, text_body="error")

        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = error_response
            # Simulate raise_for_status raising HTTPStatusError
            mock_client.get.return_value.raise_for_status = lambda: (_ for _ in ()).throw(
                httpx.HTTPStatusError(
                    f"HTTP {status_code}",
                    request=httpx.Request("GET", "https://rules.example.com/api/v1/rules"),
                    response=error_response,
                )
            )

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI
        assert str(status_code) in result.message


# ---------------------------------------------------------------------------
# fetch_rules_from_mcp — connection / timeout errors
# ---------------------------------------------------------------------------


class TestFetchRulesFromMcpConnectionErrors:
    def test_connect_error_returns_rule_load_error(self) -> None:
        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.side_effect = httpx.ConnectError("Connection refused")

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI
        assert "connect" in result.message.lower() or "mcp" in result.message.lower()

    def test_timeout_returns_rule_load_error(self) -> None:
        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.side_effect = httpx.TimeoutException("Timed out")

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI
        assert "timed out" in result.message.lower()

    def test_generic_request_error_returns_rule_load_error(self) -> None:
        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.side_effect = httpx.RequestError("Network failure")

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI


# ---------------------------------------------------------------------------
# fetch_rules_from_mcp — invalid response body
# ---------------------------------------------------------------------------


class TestFetchRulesFromMcpInvalidBody:
    def test_non_json_response_returns_rule_load_error(self) -> None:
        mock_response = _make_response(200, text_body="not json at all")

        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI
        assert "json" in result.message.lower()

    def test_json_object_response_returns_rule_load_error(self) -> None:
        mock_response = _make_response(200, json_body={"rules": _SAMPLE_RULES})

        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI
        assert "list" in result.message.lower() or "dict" in result.message.lower()

    def test_json_string_response_returns_rule_load_error(self) -> None:
        mock_response = _make_response(200, json_body="just a string")

        with patch("httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_response

            with patch.object(sys, "argv", ["policy-dq"]):
                result = fetch_rules_from_mcp(_SAMPLE_URI)

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI


# ---------------------------------------------------------------------------
# fetch_rules_from_mcp — credential detection blocks network call
# ---------------------------------------------------------------------------


class TestFetchRulesFromMcpCredentialGuard:
    def test_api_key_in_argv_blocks_connection(self) -> None:
        with patch("httpx.Client") as mock_client_cls, \
             patch.object(sys, "argv", ["policy-dq", "--api-key=leaked"]):
            result = fetch_rules_from_mcp(_SAMPLE_URI)

            # httpx.Client must never be called
            mock_client_cls.assert_not_called()

        assert isinstance(result, RuleLoadError)
        assert result.source == _SAMPLE_URI
        # The leaked value must NOT appear in the error message
        assert "leaked" not in result.message

    def test_token_in_argv_blocks_connection(self) -> None:
        with patch("httpx.Client") as mock_client_cls, \
             patch.object(sys, "argv", ["policy-dq", "--token", "mytoken"]):
            result = fetch_rules_from_mcp(_SAMPLE_URI)
            mock_client_cls.assert_not_called()

        assert isinstance(result, RuleLoadError)
        assert "mytoken" not in result.message

    def test_password_in_argv_blocks_connection(self) -> None:
        with patch("httpx.Client") as mock_client_cls, \
             patch.object(sys, "argv", ["policy-dq", "--password=hunter2"]):
            result = fetch_rules_from_mcp(_SAMPLE_URI)
            mock_client_cls.assert_not_called()

        assert isinstance(result, RuleLoadError)
        assert "hunter2" not in result.message
