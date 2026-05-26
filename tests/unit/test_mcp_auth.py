"""
Unit tests for src/policy_dq/mcp/auth.py

Tests verify that:
- Credentials are loaded from environment variables (not hardcoded or passed as args)
- Missing credentials are handled gracefully (partial or empty dict returned)
- The function never raises on missing env vars

Requirements: 5.4
"""

from __future__ import annotations

import importlib
import sys

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _reload_auth_module() -> object:
    """Re-import auth.py so load_dotenv() runs fresh in each test."""
    module_name = "policy_dq.mcp.auth"
    if module_name in sys.modules:
        del sys.modules[module_name]
    return importlib.import_module(module_name)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestGetMcpCredentials:
    """Tests for get_mcp_credentials()."""

    def test_returns_both_credentials_when_env_vars_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Both api_key and endpoint_url are returned when env vars are set."""
        monkeypatch.setenv("MCP_API_KEY", "test-api-key-123")
        monkeypatch.setenv("MCP_ENDPOINT_URL", "https://mcp.example.com/api/v1")

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert creds["api_key"] == "test-api-key-123"
        assert creds["endpoint_url"] == "https://mcp.example.com/api/v1"

    def test_returns_empty_dict_when_no_env_vars(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns an empty dict when neither env var is set."""
        monkeypatch.delenv("MCP_API_KEY", raising=False)
        monkeypatch.delenv("MCP_ENDPOINT_URL", raising=False)

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert creds == {}

    def test_returns_partial_dict_when_only_api_key_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns only api_key when MCP_ENDPOINT_URL is absent."""
        monkeypatch.setenv("MCP_API_KEY", "only-key")
        monkeypatch.delenv("MCP_ENDPOINT_URL", raising=False)

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert creds == {"api_key": "only-key"}
        assert "endpoint_url" not in creds

    def test_returns_partial_dict_when_only_endpoint_url_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Returns only endpoint_url when MCP_API_KEY is absent."""
        monkeypatch.delenv("MCP_API_KEY", raising=False)
        monkeypatch.setenv("MCP_ENDPOINT_URL", "https://mcp.example.com")

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert creds == {"endpoint_url": "https://mcp.example.com"}
        assert "api_key" not in creds

    def test_omits_empty_string_values(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Empty-string env vars are treated as absent (not included in result)."""
        monkeypatch.setenv("MCP_API_KEY", "")
        monkeypatch.setenv("MCP_ENDPOINT_URL", "")

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert creds == {}

    def test_omits_whitespace_only_values(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Whitespace-only env vars are treated as absent."""
        monkeypatch.setenv("MCP_API_KEY", "   ")
        monkeypatch.setenv("MCP_ENDPOINT_URL", "\t\n")

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert creds == {}

    def test_does_not_raise_when_env_vars_missing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """get_mcp_credentials() never raises, even with no env vars."""
        monkeypatch.delenv("MCP_API_KEY", raising=False)
        monkeypatch.delenv("MCP_ENDPOINT_URL", raising=False)

        auth = _reload_auth_module()
        # Should not raise any exception
        try:
            auth.get_mcp_credentials()  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            pytest.fail(f"get_mcp_credentials() raised unexpectedly: {exc}")

    def test_return_type_is_dict_of_str(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Return value is always dict[str, str]."""
        monkeypatch.setenv("MCP_API_KEY", "key-value")
        monkeypatch.setenv("MCP_ENDPOINT_URL", "https://example.com")

        auth = _reload_auth_module()
        creds = auth.get_mcp_credentials()  # type: ignore[attr-defined]

        assert isinstance(creds, dict)
        for k, v in creds.items():
            assert isinstance(k, str), f"Key {k!r} is not a str"
            assert isinstance(v, str), f"Value for {k!r} is not a str"
