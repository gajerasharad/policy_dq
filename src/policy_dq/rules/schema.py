"""
Rule schema validation and Rule object construction.

This module is responsible for validating raw rule dictionaries (as loaded from
YAML or JSON sources) against the rule schema and constructing typed ``Rule``
objects.  All schema errors are returned as ``RuleLoadError`` values — no
exceptions are raised for expected validation failures.
"""

from __future__ import annotations

import re
from typing import Any

from policy_dq.models import Rule, RuleLoadError, RuleType, Severity

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_VALID_RULE_TYPES: frozenset[str] = frozenset(rt.value for rt in RuleType)
_VALID_SEVERITIES: frozenset[str] = frozenset(s.value for s in Severity)

# Rule types for which ``field`` may be None (cross_field rules store their
# field references inside ``params`` as ``field_a`` / ``field_b``).
_FIELD_OPTIONAL_TYPES: frozenset[str] = frozenset({RuleType.CROSS_FIELD.value})


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def validate_and_build_rules(
    raw_rules: list[dict[str, Any]],
    source: str,
) -> list[Rule] | RuleLoadError:
    """Validate *raw_rules* against the rule schema and return typed ``Rule`` objects.

    Each dict in *raw_rules* is validated in order.  The function returns on
    the **first** validation error encountered, wrapping it in a
    ``RuleLoadError`` that identifies the rule name (when available) and the
    specific problem.

    Args:
        raw_rules: List of raw rule dictionaries as parsed from a YAML or JSON
                   source.
        source:    File path or MCP URI of the rule source (used in error
                   messages).

    Returns:
        A ``list[Rule]`` when all rules are valid, or a ``RuleLoadError``
        describing the first validation failure.
    """
    rules: list[Rule] = []

    for raw in raw_rules:
        result = _validate_and_build_one(raw, source)
        if isinstance(result, RuleLoadError):
            return result
        rules.append(result)

    return rules


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _validate_and_build_one(
    raw: dict[str, Any],
    source: str,
) -> Rule | RuleLoadError:
    """Validate a single raw rule dict and return a ``Rule`` or ``RuleLoadError``."""

    # ------------------------------------------------------------------
    # 1. Validate ``name`` — required for all rules
    # ------------------------------------------------------------------
    name: str | None = raw.get("name")
    if not name:
        return RuleLoadError(
            source=source,
            message="Rule is missing required field 'name'.",
            rule_name=None,
        )

    # ------------------------------------------------------------------
    # 2. Validate ``type`` — required, must be a recognized RuleType value
    # ------------------------------------------------------------------
    raw_type: Any = raw.get("type")
    if raw_type is None:
        return RuleLoadError(
            source=source,
            message="Rule is missing required field 'type'.",
            rule_name=name,
        )
    if raw_type not in _VALID_RULE_TYPES:
        return RuleLoadError(
            source=source,
            message=(
                f"Rule '{name}' has unrecognized type '{raw_type}'. "
                f"Valid types are: {', '.join(sorted(_VALID_RULE_TYPES))}."
            ),
            rule_name=name,
        )

    rule_type = RuleType(raw_type)

    # ------------------------------------------------------------------
    # 3. Validate ``field`` — required unless the rule type allows None
    # ------------------------------------------------------------------
    field: str | None = raw.get("field")
    if field is None and raw_type not in _FIELD_OPTIONAL_TYPES:
        return RuleLoadError(
            source=source,
            message=f"Rule '{name}' is missing required field 'field'.",
            rule_name=name,
        )

    # ------------------------------------------------------------------
    # 4. Validate ``severity`` — optional; default to "error"
    # ------------------------------------------------------------------
    raw_severity: Any = raw.get("severity")
    if raw_severity is None:
        severity = Severity.ERROR
    elif raw_severity not in _VALID_SEVERITIES:
        return RuleLoadError(
            source=source,
            message=(
                f"Rule '{name}' has invalid severity '{raw_severity}'. "
                f"Valid values are: {', '.join(sorted(_VALID_SEVERITIES))}."
            ),
            rule_name=name,
        )
    else:
        severity = Severity(raw_severity)

    # ------------------------------------------------------------------
    # 5. Collect params (everything except the schema-level keys)
    # ------------------------------------------------------------------
    _SCHEMA_KEYS = {"name", "type", "field", "severity"}
    params: dict[str, Any] = {k: v for k, v in raw.items() if k not in _SCHEMA_KEYS}

    # ------------------------------------------------------------------
    # 6. Rule-type-specific param validation
    # ------------------------------------------------------------------
    if rule_type == RuleType.NUMERIC_RANGE:
        error = _validate_numeric_range_params(name, params, source)
        if error is not None:
            return error

    if rule_type == RuleType.REGEX:
        error = _validate_regex_params(name, params, source)
        if error is not None:
            return error

    # ------------------------------------------------------------------
    # 7. Construct and return the Rule
    # ------------------------------------------------------------------
    return Rule(
        name=name,
        type=rule_type,
        field=field,
        severity=severity,
        params=params,
    )


def _validate_numeric_range_params(
    rule_name: str,
    params: dict[str, Any],
    source: str,
) -> RuleLoadError | None:
    """Return a ``RuleLoadError`` if ``min > max`` for a numeric_range rule."""
    min_val: Any = params.get("min")
    max_val: Any = params.get("max")

    if min_val is not None and max_val is not None:
        try:
            min_float = float(min_val)
            max_float = float(max_val)
        except (TypeError, ValueError):
            # Non-numeric min/max will be caught at validation time, not here.
            return None

        if min_float > max_float:
            return RuleLoadError(
                source=source,
                message=(
                    f"Rule '{rule_name}' has invalid numeric_range params: "
                    f"min ({min_val}) must not be greater than max ({max_val})."
                ),
                rule_name=rule_name,
            )

    return None


def _validate_regex_params(
    rule_name: str,
    params: dict[str, Any],
    source: str,
) -> RuleLoadError | None:
    """Return a ``RuleLoadError`` if the regex ``pattern`` is not a valid Python regex."""
    pattern: Any = params.get("pattern")

    if pattern is None:
        # Missing pattern is a validator concern, not a schema concern here.
        return None

    try:
        re.compile(str(pattern))
    except re.error as exc:
        return RuleLoadError(
            source=source,
            message=(
                f"Rule '{rule_name}' has an invalid regex pattern '{pattern}': {exc}."
            ),
            rule_name=rule_name,
        )

    return None
