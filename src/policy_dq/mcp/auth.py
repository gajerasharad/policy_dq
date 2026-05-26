"""
MCP credential loader for policy-dq.

Credentials are read **exclusively** from environment variables loaded by
``python-dotenv``.  They are never accepted as function arguments, never
hardcoded, and never logged or printed.

Environment variables
---------------------
MCP_API_KEY
    API key used to authenticate with the MCP-backed rule source.
MCP_ENDPOINT_URL
    Base URL of the MCP endpoint (e.g. ``https://mcp.example.com/api/v1``).

Both variables are optional.  If a variable is absent, empty, or contains
only whitespace it is silently omitted from the returned dict.

Requirements: 5.4, 5.5
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

# Load .env file into the process environment on module import.
# ``override=False`` means existing environment variables take precedence
# over values in the .env file, which is the conventional behaviour.
load_dotenv(override=False)

# ---------------------------------------------------------------------------
# Mapping: env-var name → credential dict key
# ---------------------------------------------------------------------------

_ENV_VAR_MAP: dict[str, str] = {
    "MCP_API_KEY": "api_key",
    "MCP_ENDPOINT_URL": "endpoint_url",
}


def get_mcp_credentials() -> dict[str, str]:
    """Return MCP credentials read from environment variables.

    Each recognised environment variable is included in the result only when
    its value is present and non-empty (after stripping whitespace).  If no
    variables are set, an empty dict is returned.

    Returns:
        A ``dict[str, str]`` mapping credential names to their values.
        Possible keys: ``"api_key"``, ``"endpoint_url"``.

    Note:
        This function never raises.  Missing or blank environment variables
        are silently omitted from the result.
    """
    credentials: dict[str, str] = {}

    for env_var, cred_key in _ENV_VAR_MAP.items():
        raw_value = os.environ.get(env_var, "")
        stripped = raw_value.strip()
        if stripped:
            credentials[cred_key] = stripped

    return credentials
