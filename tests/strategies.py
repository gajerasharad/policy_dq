"""
Reusable Hypothesis strategies for property-based tests.

All strategies are importable from this module and shared across
``tests/unit/test_properties.py`` and any other property-based test files.
"""

from __future__ import annotations

import string
from datetime import date, timedelta
from typing import Any

from hypothesis import strategies as st

from policy_dq.models import (
    Dataset,
    Record,
    Rule,
    RuleType,
    Severity,
    ValidationResult,
    Violation,
    ViolationSummary,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Printable ASCII text that is safe to use as field names / rule names.
_safe_text = st.text(
    alphabet=string.ascii_letters + string.digits + "_",
    min_size=1,
    max_size=20,
)

# A small set of field names so strategies can share them predictably.
_field_names = st.sampled_from(["age", "score", "amount", "value", "count"])

# Numeric values that fit comfortably in float arithmetic.
_finite_floats = st.floats(
    min_value=-1_000_000.0,
    max_value=1_000_000.0,
    allow_nan=False,
    allow_infinity=False,
)

_integers = st.integers(min_value=-1_000_000, max_value=1_000_000)

_numeric_values = st.one_of(_integers, _finite_floats)


# ---------------------------------------------------------------------------
# 1. severity_strategy
# ---------------------------------------------------------------------------


def severity_strategy() -> st.SearchStrategy[Severity]:
    """Generate arbitrary :class:`~policy_dq.models.Severity` enum values."""
    return st.sampled_from(list(Severity))


# ---------------------------------------------------------------------------
# 2. validation_result_strategy
# ---------------------------------------------------------------------------


@st.composite
def _violation_strategy(draw: st.DrawFn) -> Violation:
    """Generate an arbitrary :class:`~policy_dq.models.Violation`."""
    severity = draw(severity_strategy())
    field_name: str | None = draw(st.one_of(st.none(), _safe_text))
    record_index: int | None = draw(
        st.one_of(st.none(), st.integers(min_value=0, max_value=999))
    )
    return Violation(
        rule_name=draw(_safe_text),
        field_name=field_name,
        record_index=record_index,
        severity=severity,
        message=draw(st.text(min_size=1, max_size=100)),
    )


@st.composite
def validation_result_strategy(draw: st.DrawFn) -> ValidationResult:
    """Generate arbitrary :class:`~policy_dq.models.ValidationResult` objects.

    The ``passed`` field is computed correctly from the violations and
    threshold so that Property 2 (severity threshold consistency) holds.
    """
    violations: tuple[Violation, ...] = tuple(
        draw(st.lists(_violation_strategy(), min_size=0, max_size=10))
    )
    threshold = draw(severity_strategy())
    from policy_dq.models import SEVERITY_ORDER

    passed = not any(
        SEVERITY_ORDER[v.severity] >= SEVERITY_ORDER[threshold]
        for v in violations
    )
    record_count = draw(st.integers(min_value=0, max_value=1000))
    # ISO 8601 UTC timestamp — use a fixed-format string for simplicity.
    timestamp = draw(
        st.dates(
            min_value=date(2020, 1, 1),
            max_value=date(2030, 12, 31),
        ).map(lambda d: d.isoformat() + "T00:00:00Z")
    )
    return ValidationResult(
        input_file=draw(_safe_text) + ".csv",
        rule_source=draw(_safe_text) + ".yaml",
        timestamp=timestamp,
        record_count=record_count,
        violations=violations,
        severity_threshold=threshold,
        passed=passed,
    )


# ---------------------------------------------------------------------------
# 3. record_strategy
# ---------------------------------------------------------------------------


@st.composite
def record_strategy(draw: st.DrawFn) -> Record:
    """Generate arbitrary :class:`~policy_dq.models.Record` objects."""
    index = draw(st.integers(min_value=0, max_value=999))
    # Generate a small dict of field_name -> value
    field_values: dict[str, Any] = draw(
        st.dictionaries(
            keys=_safe_text,
            values=st.one_of(
                st.none(),
                st.text(max_size=50),
                _integers,
                _finite_floats,
                st.booleans(),
            ),
            min_size=0,
            max_size=5,
        )
    )
    return Record(index=index, fields=field_values)


# ---------------------------------------------------------------------------
# 4. dataset_strategy
# ---------------------------------------------------------------------------


@st.composite
def dataset_strategy(draw: st.DrawFn) -> Dataset:
    """Generate :class:`~policy_dq.models.Dataset` objects with arbitrary records."""
    records_list: list[Record] = draw(
        st.lists(record_strategy(), min_size=0, max_size=20)
    )
    # Re-index records so indices are 0-based and contiguous.
    records = tuple(
        Record(index=i, fields=r.fields) for i, r in enumerate(records_list)
    )
    return Dataset(
        source_file=draw(_safe_text) + ".csv",
        records=records,
    )


# ---------------------------------------------------------------------------
# 5. required_field_rule_strategy
# ---------------------------------------------------------------------------


@st.composite
def required_field_rule_strategy(draw: st.DrawFn) -> Rule:
    """Generate :class:`~policy_dq.models.Rule` objects of type ``required_field``."""
    return Rule(
        name=draw(_safe_text),
        type=RuleType.REQUIRED_FIELD,
        field=draw(_field_names),
        severity=draw(severity_strategy()),
        params={},
    )


# ---------------------------------------------------------------------------
# 6. numeric_range_rule_strategy
# ---------------------------------------------------------------------------


@st.composite
def numeric_range_rule_strategy(draw: st.DrawFn) -> Rule:
    """Generate ``numeric_range`` :class:`~policy_dq.models.Rule` objects.

    Guarantees ``min <= max`` when both bounds are present.
    """
    # Decide which bounds to include: min-only, max-only, or both.
    include_min = draw(st.booleans())
    include_max = draw(st.booleans())
    # Ensure at least one bound is present.
    if not include_min and not include_max:
        include_min = True

    params: dict[str, Any] = {}
    if include_min and include_max:
        low = draw(st.floats(min_value=-1000.0, max_value=0.0, allow_nan=False, allow_infinity=False))
        high = draw(st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False))
        params["min"] = low
        params["max"] = high
    elif include_min:
        params["min"] = draw(st.floats(min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False))
    else:
        params["max"] = draw(st.floats(min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False))

    return Rule(
        name=draw(_safe_text),
        type=RuleType.NUMERIC_RANGE,
        field=draw(_field_names),
        severity=draw(severity_strategy()),
        params=params,
    )


# ---------------------------------------------------------------------------
# 7. numeric_record_strategy
# ---------------------------------------------------------------------------


def numeric_record_strategy(rule: Rule) -> st.SearchStrategy[Record]:
    """Generate :class:`~policy_dq.models.Record` objects with a numeric field
    matching *rule*'s field name.

    The generated value may be numeric or a non-numeric string so that both
    the in-bounds and out-of-bounds (including non-numeric) paths are covered.
    """
    assert rule.field is not None, "numeric_record_strategy requires rule.field to be set"

    @st.composite
    def _inner(draw: st.DrawFn) -> Record:
        index = draw(st.integers(min_value=0, max_value=999))
        value: Any = draw(
            st.one_of(
                _numeric_values,
                st.text(alphabet=string.ascii_letters, min_size=1, max_size=5),
            )
        )
        return Record(index=index, fields={rule.field: value})  # type: ignore[index]

    return _inner()


# ---------------------------------------------------------------------------
# 8. dataset_with_duplicates_strategy
# ---------------------------------------------------------------------------


@st.composite
def dataset_with_duplicates_strategy(draw: st.DrawFn) -> Dataset:
    """Generate :class:`~policy_dq.models.Dataset` objects where at least one
    field value is duplicated across two or more records."""
    field_name = draw(_field_names)
    # A value that will be duplicated.
    dup_value: Any = draw(
        st.one_of(
            st.text(min_size=1, max_size=10),
            st.integers(min_value=0, max_value=100),
        )
    )
    # Number of duplicate records (at least 2).
    dup_count = draw(st.integers(min_value=2, max_value=5))
    # Optional extra unique records.
    extra_count = draw(st.integers(min_value=0, max_value=5))

    records: list[Record] = []
    idx = 0
    for _ in range(dup_count):
        records.append(Record(index=idx, fields={field_name: dup_value}))
        idx += 1
    for _ in range(extra_count):
        unique_val = draw(st.text(min_size=6, max_size=15))
        records.append(Record(index=idx, fields={field_name: unique_val}))
        idx += 1

    return Dataset(
        source_file=draw(_safe_text) + ".csv",
        records=tuple(records),
    )


# ---------------------------------------------------------------------------
# 9. uniqueness_rule_strategy
# ---------------------------------------------------------------------------


@st.composite
def uniqueness_rule_strategy(draw: st.DrawFn) -> Rule:
    """Generate :class:`~policy_dq.models.Rule` objects of type ``uniqueness``."""
    return Rule(
        name=draw(_safe_text),
        type=RuleType.UNIQUENESS,
        field=draw(_field_names),
        severity=draw(severity_strategy()),
        params={},
    )


# ---------------------------------------------------------------------------
# 10. rule_definitions_strategy
# ---------------------------------------------------------------------------


@st.composite
def rule_definitions_strategy(draw: st.DrawFn) -> list[dict[str, Any]]:
    """Generate a ``list[dict]`` of raw rule definitions suitable for
    YAML/JSON normalization tests (Property 6).

    Each dict has the keys expected by ``rules/schema.py``.
    """
    rule_type = draw(
        st.sampled_from([
            "required_field",
            "type_check",
            "numeric_range",
            "uniqueness",
            "cross_field",
        ])
    )
    severity = draw(st.sampled_from(["error", "warning", "info"]))
    base: dict[str, Any] = {
        "name": draw(_safe_text),
        "type": rule_type,
        "severity": severity,
    }

    if rule_type == "required_field":
        base["field"] = draw(_field_names)
    elif rule_type == "type_check":
        base["field"] = draw(_field_names)
        base["params"] = {"expected_type": draw(st.sampled_from(["string", "integer", "float", "boolean", "date"]))}
    elif rule_type == "numeric_range":
        base["field"] = draw(_field_names)
        low = draw(st.floats(min_value=-100.0, max_value=0.0, allow_nan=False, allow_infinity=False))
        high = draw(st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False))
        base["params"] = {"min": low, "max": high}
    elif rule_type == "uniqueness":
        base["field"] = draw(_field_names)
    elif rule_type == "cross_field":
        base["field"] = None
        field_a = draw(_field_names)
        field_b = draw(_field_names)
        operator = draw(st.sampled_from([">=", "<=", "=="]))
        base["params"] = {"field_a": field_a, "field_b": field_b, "operator": operator}

    count = draw(st.integers(min_value=1, max_value=5))
    # Build a list of *count* rules, varying names to avoid duplicates.
    rules: list[dict[str, Any]] = []
    for i in range(count):
        rule_copy = dict(base)
        rule_copy["name"] = base["name"] + str(i)
        rules.append(rule_copy)
    return rules


# ---------------------------------------------------------------------------
# 11. rule_strategy
# ---------------------------------------------------------------------------


@st.composite
def rule_strategy(draw: st.DrawFn) -> Rule:
    """Generate arbitrary :class:`~policy_dq.models.Rule` objects of any type."""
    rule_type: RuleType = draw(st.sampled_from(list(RuleType)))
    field: str | None
    params: dict[str, Any] = {}

    if rule_type == RuleType.REQUIRED_FIELD:
        field = draw(_field_names)
    elif rule_type == RuleType.TYPE_CHECK:
        field = draw(_field_names)
        params = {"expected_type": draw(st.sampled_from(["string", "integer", "float", "boolean", "date"]))}
    elif rule_type == RuleType.REGEX:
        field = draw(_field_names)
        params = {"pattern": draw(st.sampled_from([r"^\d+$", r"^[a-z]+$", r".*"]))}
    elif rule_type == RuleType.NUMERIC_RANGE:
        field = draw(_field_names)
        low = draw(st.floats(min_value=-100.0, max_value=0.0, allow_nan=False, allow_infinity=False))
        high = draw(st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False))
        params = {"min": low, "max": high}
    elif rule_type == RuleType.UNIQUENESS:
        field = draw(_field_names)
    else:  # CROSS_FIELD
        field = None
        field_a = draw(_field_names)
        field_b = draw(_field_names)
        operator = draw(st.sampled_from([">=", "<=", "=="]))
        params = {"field_a": field_a, "field_b": field_b, "operator": operator}

    return Rule(
        name=draw(_safe_text),
        type=rule_type,
        field=field,
        severity=draw(severity_strategy()),
        params=params,
    )


# ---------------------------------------------------------------------------
# 12. type_check_rule_strategy
# ---------------------------------------------------------------------------


@st.composite
def type_check_rule_strategy(draw: st.DrawFn) -> Rule:
    """Generate :class:`~policy_dq.models.Rule` objects of type ``type_check``."""
    expected_type = draw(
        st.sampled_from(["string", "integer", "float", "boolean", "date"])
    )
    return Rule(
        name=draw(_safe_text),
        type=RuleType.TYPE_CHECK,
        field=draw(_field_names),
        severity=draw(severity_strategy()),
        params={"expected_type": expected_type},
    )


# ---------------------------------------------------------------------------
# 13. record_with_typed_value_strategy
# ---------------------------------------------------------------------------


@st.composite
def record_with_typed_value_strategy(draw: st.DrawFn) -> tuple[Rule, Record]:
    """Generate ``(Rule, Record)`` pairs where the record has a field matching
    the rule's field name with a value that may or may not match the expected type.

    Covers both matching and non-matching values so Property 9 exercises both
    the violation and no-violation paths.
    """
    rule = draw(type_check_rule_strategy())
    assert rule.field is not None

    expected_type: str = rule.params["expected_type"]

    # Build a value that either matches or doesn't match the expected type.
    matching_value: Any
    if expected_type == "string":
        matching_value = draw(st.text(max_size=20))
    elif expected_type == "integer":
        matching_value = draw(st.integers(min_value=-1000, max_value=1000))
    elif expected_type == "float":
        matching_value = draw(
            st.floats(min_value=-1000.0, max_value=1000.0, allow_nan=False, allow_infinity=False)
        )
    elif expected_type == "boolean":
        matching_value = draw(st.sampled_from(["true", "false", "True", "False", "1", "0", True, False]))
    else:  # date
        d = draw(
            st.dates(min_value=date(2000, 1, 1), max_value=date(2030, 12, 31))
        )
        matching_value = d.isoformat()

    # Randomly decide whether to use the matching value or a non-matching one.
    use_matching = draw(st.booleans())
    if use_matching:
        value: Any = matching_value
    else:
        # Non-matching: use a string that is clearly not the expected type
        # (except for "string" where everything is a string — use None instead).
        if expected_type == "string":
            value = None
        else:
            value = draw(st.text(alphabet=string.ascii_letters, min_size=3, max_size=10))

    index = draw(st.integers(min_value=0, max_value=999))
    return rule, Record(index=index, fields={rule.field: value})


# ---------------------------------------------------------------------------
# 14. cross_field_rule_strategy
# ---------------------------------------------------------------------------


@st.composite
def cross_field_rule_strategy(draw: st.DrawFn) -> Rule:
    """Generate :class:`~policy_dq.models.Rule` objects of type ``cross_field``
    with valid operators (``>=``, ``<=``, ``==``).
    """
    operator = draw(st.sampled_from([">=", "<=", "=="]))
    field_a = draw(_field_names)
    field_b = draw(_field_names)
    return Rule(
        name=draw(_safe_text),
        type=RuleType.CROSS_FIELD,
        field=None,
        severity=draw(severity_strategy()),
        params={"field_a": field_a, "field_b": field_b, "operator": operator},
    )


# ---------------------------------------------------------------------------
# 15. record_with_two_fields_strategy
# ---------------------------------------------------------------------------


@st.composite
def record_with_two_fields_strategy(draw: st.DrawFn) -> Record:
    """Generate :class:`~policy_dq.models.Record` objects with two numeric fields.

    The field names are drawn from ``_field_names`` and the values are finite
    floats, making them suitable for cross-field numeric comparisons.
    """
    # Pick two distinct field names.
    all_names = ["age", "score", "amount", "value", "count"]
    field_a, field_b = draw(
        st.lists(
            st.sampled_from(all_names),
            min_size=2,
            max_size=2,
            unique=True,
        )
    )
    val_a = draw(_numeric_values)
    val_b = draw(_numeric_values)
    index = draw(st.integers(min_value=0, max_value=999))
    return Record(index=index, fields={field_a: val_a, field_b: val_b})
