"""
Rule loader dispatcher for policy-dq.

This module is the single entry point for loading rules from any supported
source.  It inspects the *source* string and dispatches to the appropriate
backend:

- ``.yaml`` / ``.yml`` extension  → :func:`~policy_dq.rules.yaml_loader.load_yaml_rules`
- ``.json`` extension             → :func:`~policy_dq.rules.json_loader.load_json_rules`
- ``mcp://`` URI prefix           → :func:`~policy_dq.mcp.client.fetch_rules_from_mcp`
- Anything else                   → :class:`~policy_dq.models.RuleLoadError`

After the raw dicts are obtained from the backend, they are passed to
:func:`~policy_dq.rules.schema.validate_and_build_rules` which validates the
schema and constructs typed :class:`~policy_dq.models.Rule` objects.
"""

from __future__ import annotations

from policy_dq.models import Rule, RuleLoadError
from policy_dq.rules.json_loader import load_json_rules
from policy_dq.rules.schema import validate_and_build_rules
from policy_dq.rules.yaml_loader import load_yaml_rules

# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

_YAML_EXTENSIONS: frozenset[str] = frozenset({".yaml", ".yml"})
_JSON_EXTENSION: str = ".json"
_MCP_SCHEME: str = "mcp://"


def load_rules(source: str) -> list[Rule] | RuleLoadError:
    """Load and normalize rules from a file path or MCP URI.

    Dispatches to the appropriate backend based on the *source* string:

    - Files ending in ``.yaml`` or ``.yml`` are loaded with the YAML loader.
    - Files ending in ``.json`` are loaded with the JSON loader.
    - URIs starting with ``mcp://`` are fetched via the MCP client.
    - Any other value returns a :class:`~policy_dq.models.RuleLoadError`.

    After loading, raw rule dicts are validated and converted to typed
    :class:`~policy_dq.models.Rule` objects by
    :func:`~policy_dq.rules.schema.validate_and_build_rules`.

    Args:
        source: File path (absolute or relative) or MCP URI of the rule source.

    Returns:
        A ``list[Rule]`` on success, or a :class:`RuleLoadError` describing
        the first failure encountered.
    """
    source_lower = source.lower()

    # ------------------------------------------------------------------
    # Dispatch: YAML
    # ------------------------------------------------------------------
    if any(source_lower.endswith(ext) for ext in _YAML_EXTENSIONS):
        raw_result = load_yaml_rules(source)
        if isinstance(raw_result, RuleLoadError):
            return raw_result
        return validate_and_build_rules(raw_result, source)

    # ------------------------------------------------------------------
    # Dispatch: JSON
    # ------------------------------------------------------------------
    if source_lower.endswith(_JSON_EXTENSION):
        raw_result = load_json_rules(source)
        if isinstance(raw_result, RuleLoadError):
            return raw_result
        return validate_and_build_rules(raw_result, source)

    # ------------------------------------------------------------------
    # Dispatch: MCP
    # ------------------------------------------------------------------
    if source.startswith(_MCP_SCHEME):
        return _load_from_mcp(source)

    # ------------------------------------------------------------------
    # Unsupported source
    # ------------------------------------------------------------------
    return RuleLoadError(
        source=source,
        message=(
            f"Unsupported rule source: '{source}'. "
            "Expected a '.yaml', '.yml', or '.json' file path, "
            "or an MCP URI starting with 'mcp://'."
        ),
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _load_from_mcp(uri: str) -> list[Rule] | RuleLoadError:
    """Attempt to load rules from an MCP-backed source.

    The MCP client module (``policy_dq.mcp.client``) is imported lazily so
    that the rest of the rule-loading pipeline works even when the optional
    MCP dependencies are not installed.  If the module is unavailable, a
    descriptive :class:`~policy_dq.models.RuleLoadError` is returned.

    Args:
        uri: The ``mcp://`` URI identifying the rule source.

    Returns:
        A ``list[Rule]`` on success, or a :class:`RuleLoadError` on failure.
    """
    try:
        from policy_dq.mcp.client import fetch_rules_from_mcp  # noqa: PLC0415
    except ImportError:
        return RuleLoadError(
            source=uri,
            message=(
                "MCP rule loading is not yet configured. "
                "The 'policy_dq.mcp.client' module could not be imported. "
                "Ensure the MCP client dependencies are installed and "
                "'src/policy_dq/mcp/client.py' exists."
            ),
        )

    raw_result = fetch_rules_from_mcp(uri)
    if isinstance(raw_result, RuleLoadError):
        return raw_result
    return validate_and_build_rules(raw_result, uri)
