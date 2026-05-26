"""
MCP HTTP client for policy-dq.

Fetches raw rule definitions from an MCP-backed source identified by an
``mcp://`` URI.  The URI is converted to an HTTP/HTTPS URL before the
request is made.

Security contract
-----------------
* Credentials are read exclusively from environment variables via
  :func:`~policy_dq.mcp.auth.get_mcp_credentials`.  They are NEVER
  accepted as function arguments or read from CLI flags.
* Before making any network connection, ``sys.argv`` is scanned for
  credential-like flags (``--api-key``, ``--token``, ``--password``,
  ``--secret``).  If any are found, a :class:`~policy_dq.models.RuleLoadError`
  is returned immediately without connecting.
* Credential values are never logged or printed.
"""

from __future__ import annotations

import sys
from typing import Any

import httpx

from policy_dq.mcp.auth import get_mcp_credentials
from policy_dq.models import RuleLoadError

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MCP_SCHEME: str = "mcp://"
_HTTP_SCHEME: str = "http://"
_HTTPS_SCHEME: str = "https://"

#: CLI argument prefixes that indicate a credential is being passed on the
#: command line.  Detection is case-insensitive.
_CREDENTIAL_ARG_PREFIXES: tuple[str, ...] = (
    "--api-key",
    "--token",
    "--password",
    "--secret",
)

#: Default HTTP request timeout in seconds.
_DEFAULT_TIMEOUT: float = 30.0


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def fetch_rules_from_mcp(uri: str) -> list[dict[str, Any]] | RuleLoadError:
    """Fetch raw rule definitions from an MCP-backed source.

    The ``mcp://`` URI is converted to an HTTP/HTTPS URL and a GET request
    is made with credentials supplied as HTTP headers.

    Security checks are performed *before* any network activity:

    1. ``sys.argv`` is scanned for credential-like flags.  If any are found,
       a :class:`~policy_dq.models.RuleLoadError` is returned immediately.

    Args:
        uri: An ``mcp://`` URI identifying the rule source.

    Returns:
        A ``list[dict]`` of raw rule definitions on success, or a
        :class:`~policy_dq.models.RuleLoadError` describing the failure.

    Error conditions:
        - Credential flags detected in ``sys.argv`` → ``RuleLoadError``
          (no network connection is made).
        - Unreachable host / connection timeout → ``RuleLoadError`` with
          the URI and the connection error message.
        - HTTP 4xx / 5xx response → ``RuleLoadError`` with the URI and
          the HTTP status code.
        - Response body is not valid JSON → ``RuleLoadError`` with the URI.
        - Response JSON is not a list → ``RuleLoadError`` with the URI.
    """
    # ------------------------------------------------------------------
    # SECURITY: Detect credentials in CLI args before any network call.
    # ------------------------------------------------------------------
    credential_error = _check_for_cli_credentials(uri)
    if credential_error is not None:
        return credential_error

    # ------------------------------------------------------------------
    # Convert mcp:// URI to an HTTP/HTTPS URL.
    # ------------------------------------------------------------------
    http_url = _mcp_uri_to_http_url(uri)

    # ------------------------------------------------------------------
    # Retrieve credentials from environment (never from args).
    # ------------------------------------------------------------------
    headers = get_mcp_credentials()

    # ------------------------------------------------------------------
    # Make the HTTP request.
    # ------------------------------------------------------------------
    try:
        with httpx.Client(timeout=_DEFAULT_TIMEOUT) as client:
            response = client.get(http_url, headers=headers)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        return RuleLoadError(
            source=uri,
            message=(
                f"MCP source returned HTTP {exc.response.status_code} "
                f"for URI '{uri}'."
            ),
        )
    except httpx.TimeoutException:
        return RuleLoadError(
            source=uri,
            message=f"Request to MCP source '{uri}' timed out.",
        )
    except httpx.ConnectError as exc:
        return RuleLoadError(
            source=uri,
            message=(
                f"Could not connect to MCP source '{uri}': {exc}"
            ),
        )
    except httpx.RequestError as exc:
        return RuleLoadError(
            source=uri,
            message=(
                f"Network error fetching rules from MCP source '{uri}': {exc}"
            ),
        )

    # ------------------------------------------------------------------
    # Parse and validate the response body.
    # ------------------------------------------------------------------
    try:
        payload = response.json()
    except Exception:  # noqa: BLE001
        return RuleLoadError(
            source=uri,
            message=(
                f"MCP source '{uri}' returned a response that is not valid JSON."
            ),
        )

    if not isinstance(payload, list):
        return RuleLoadError(
            source=uri,
            message=(
                f"MCP source '{uri}' returned a JSON response that is not a "
                f"list of rule definitions (got {type(payload).__name__})."
            ),
        )

    return payload  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _check_for_cli_credentials(uri: str) -> RuleLoadError | None:
    """Scan ``sys.argv`` for credential-like flags.

    Returns a :class:`~policy_dq.models.RuleLoadError` if any suspicious
    argument is found, or ``None`` if the argv is clean.

    The check is intentionally conservative: any argument whose lower-cased
    form *starts with* one of the :data:`_CREDENTIAL_ARG_PREFIXES` triggers
    the guard.  This catches both ``--api-key`` and ``--api-key=value``
    variants.

    Security note: The *value* of the detected argument is never included in
    the error message to avoid leaking credentials into logs.
    """
    argv_lower = [arg.lower() for arg in sys.argv[1:]]
    for arg in argv_lower:
        for prefix in _CREDENTIAL_ARG_PREFIXES:
            # Match "--api-key", "--api-key=value", "--token", etc.
            if arg == prefix or arg.startswith(f"{prefix}=") or arg.startswith(f"{prefix} "):
                return RuleLoadError(
                    source=uri,
                    message=(
                        "Security violation: MCP credentials must not be "
                        "passed as command-line arguments. "
                        "Use environment variables (MCP_API_KEY) instead. "
                        f"Detected credential-like flag: '{prefix}'."
                    ),
                )
    return None


def _mcp_uri_to_http_url(uri: str) -> str:
    """Convert an ``mcp://`` URI to an HTTP/HTTPS URL.

    The conversion rule is:

    * ``mcp://host/path``  → ``https://host/path``
    * ``mcp+http://host/path`` → ``http://host/path``  (explicit HTTP)

    For plain ``mcp://`` URIs, HTTPS is assumed as the secure default.

    Args:
        uri: An ``mcp://`` URI.

    Returns:
        An ``https://`` (or ``http://``) URL string.
    """
    if uri.startswith("mcp+http://"):
        return uri.replace("mcp+http://", _HTTP_SCHEME, 1)
    # Default: mcp:// → https://
    return uri.replace(_MCP_SCHEME, _HTTPS_SCHEME, 1)
