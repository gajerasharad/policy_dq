# Architecture Decisions

Records important architectural and implementation decisions, tradeoffs, scope choices, and anything intentionally deferred.

---

## 1. Return objects for errors, not exceptions

**Decision:** `ParseError` and `RuleLoadError` are frozen dataclasses returned as values, not raised as exceptions.

**Rationale:** Makes error handling explicit and type-checkable. Callers use `isinstance(result, ParseError)` rather than catching exceptions, which means mypy can enforce that errors are handled. There is no hidden control flow — a function that can fail says so in its return type (`Dataset | ParseError`).

**Tradeoff:** Callers must check the return type at every call site. This is intentional — silent error propagation is worse than verbose handling.

---

## 2. Frozen dataclasses for all domain objects

**Decision:** Every domain model (`Rule`, `Record`, `Dataset`, `Violation`, `ValidationResult`, `ParseError`, `RuleLoadError`) uses `@dataclass(frozen=True)`.

**Rationale:** Immutable objects are thread-safe, hashable, and prevent accidental mutation as data flows through the pipeline. The validation pipeline is a pure transformation: input → rules → violations → result. Mutability would add no value and introduce risk.

**Tradeoff:** Slightly more verbose construction (no in-place updates). Accepted.

---

## 3. `str, Enum` for `Severity` and `RuleType`

**Decision:** Both enums inherit from `(str, Enum)`.

**Rationale:** Enum values serialize to their string form in JSON without a custom encoder (`json.dumps(Severity.ERROR)` → `"error"`). This keeps reporters simple and makes the JSON report schema stable.

**Tradeoff:** `Severity.ERROR == "error"` evaluates to `True`, which can be surprising. The convenience outweighs the risk given the narrow scope of these types.

---

## 4. Extension-based format detection, no content sniffing

**Decision:** Both the data parser dispatcher (`parsers/dispatcher.py`) and the rule loader dispatcher (`rules/loader.py`) detect format by file extension only. No content sniffing or MIME type detection.

**Rationale:** Simple, predictable, and fails fast before touching the filesystem for unsupported types. Content sniffing adds complexity and can produce false positives.

**Tradeoff:** A `.csv` file containing JSON (or vice versa) will be passed to the wrong parser and produce a parse error rather than a helpful message. Accepted for now — the common case is well-served.

---

## 5. Fail-fast schema validation for rules

**Decision:** `rules/schema.py` returns on the first invalid rule rather than collecting all errors.

**Rationale:** A partially-valid rule set is dangerous — it could silently skip checks the user intended to run. Failing fast on the first bad rule forces the user to fix the rule file before any validation runs.

**Tradeoff:** Users with multiple errors in a rule file must fix them one at a time. Accepted — rule files are typically small and authored by hand.

---

## 6. Reporters never raise on I/O errors

**Decision:** All three reporters (`console.py`, `json_reporter.py`, `markdown_reporter.py`) catch I/O errors, log a warning to stderr, and return without raising.

**Rationale:** The validation result is the primary output. A failure to write a report file (permissions, disk full) should not hide the validation outcome from the user. The console report always runs first, so the result is always surfaced.

**Tradeoff:** Silent report-writing failures could be missed if stderr is not monitored. The warning message is explicit about what failed and why.

---

## 7. MCP integration is isolated and lazily imported

**Decision:** All MCP logic lives in `src/policy_dq/mcp/`. The MCP client is imported lazily inside `rules/loader.py:_load_from_mcp()`, not at module load time.

**Rationale:** MCP is an optional integration. The rest of the pipeline (local YAML/JSON rules) must work even if MCP dependencies are absent or misconfigured. A lazy import means an `ImportError` in the MCP module produces a descriptive `RuleLoadError` rather than crashing the entire application on startup.

**Tradeoff:** The lazy import pattern is slightly unusual. The tradeoff is explicit in the code comment.

---

## 8. MCP credentials from environment variables only

**Decision:** MCP credentials (`MCP_API_KEY`, `MCP_ENDPOINT_URL`) are read exclusively from environment variables via `python-dotenv`. They are never accepted as function arguments or CLI flags.

**Rationale:** Credentials passed on the command line appear in shell history, process listings, and logs. Environment variables are the standard secure alternative.

**Implementation detail:** The MCP client performs a pre-flight scan of `sys.argv` for credential-like flags (`--api-key`, `--token`, `--password`, `--secret`) before making any network call. If any are found, a `RuleLoadError` is returned immediately without connecting.

---

## 9. Uniqueness violations flag all occurrences, including the first

**Decision:** The uniqueness validator emits a violation for every record that shares a duplicate value — including the first occurrence.

**Rationale:** From a data-quality perspective, all records with a duplicate value are equally problematic. Flagging only the second-and-later occurrences would require the user to cross-reference records to find the full set of duplicates.

**Tradeoff:** This produces more violations than a "flag only duplicates" approach. The violation messages include occurrence numbering to make the relationship clear.

---

## 10. `ValidationResult.summary` is a computed property, not stored

**Decision:** `ViolationSummary` is computed on demand via a `@property` on `ValidationResult` rather than stored as a field.

**Rationale:** `ViolationSummary` is fully derived from `violations`. Storing it would require keeping two representations in sync. Computing it on demand keeps the model simple and avoids redundancy.

**Tradeoff:** For very large violation sets, repeated `.summary` access reiterates the violations list each time. This is not a concern at current scale. If it becomes one, memoization can be added without changing the public interface.

---

## 11. Thin CLI, four-function public API

**Decision:** `cli.py` contains no business logic — it only parses arguments, checks return types, and calls module functions. The public Python API (`__init__.py`) exposes exactly four functions: `load_rules`, `load_data`, `validate`, `generate_reports`.

**Rationale:** A thin CLI makes the core pipeline independently testable and reusable from other Python code. The four-function API mirrors the pipeline stages exactly, making it easy to understand and use.

**Tradeoff:** `generate_reports` writes both JSON and Markdown together with no way to write only one. This is intentional for simplicity — callers who need finer control can call `write_json_report` or `write_markdown_report` directly from the reporters submodules.

---

## 12. Console reporter excluded from `generate_reports`

**Decision:** `generate_reports` calls only the JSON and Markdown reporters. The console reporter is not included.

**Rationale:** Console output is a CLI concern. When `policy_dq` is used as a library, the caller controls output. Printing to stdout unconditionally from a library function would be surprising and hard to suppress.

---

## 13. `summarize` command deserializes JSON manually in the CLI

**Decision:** The `summarize` command reconstructs a `ValidationResult` from a JSON report file using helper functions in `cli.py` (`_parse_report`, `_parse_violations`). There is no `ValidationResult.from_dict()` classmethod on the model.

**Rationale:** Deserialization from JSON is only needed in one place (the `summarize` command). Promoting it to the model layer would add complexity to the single source of truth for data structures without a clear benefit.

**Tradeoff:** If a second deserialization site is ever needed, this logic should be moved to the model or a dedicated serialization module.

---

## 14. `cross_field` rule params are not validated at load time

**Decision:** `rules/schema.py` does not validate `cross_field`-specific params (`field_a`, `field_b`, `operator`) at rule-load time. These are only caught when a record is processed.

**Rationale:** The schema layer validates the common rule fields (`name`, `type`, `field`, `severity`). Rule-type-specific param validation was added for `numeric_range` (min/max ordering) and `regex` (pattern compilation) because those failures are unambiguous at load time. Cross-field param validation was deferred.

**Known gap:** A `cross_field` rule with a missing `field_a` or an unsupported `operator` will produce a violation message at validation time rather than a `RuleLoadError` at load time. This should be addressed in a future iteration.

---

## 15. FastAPI dependency is present but not yet implemented

**Decision:** `fastapi` and `uvicorn` are listed in `pyproject.toml` dependencies, but no FastAPI application exists in the source tree.

**Status:** Deferred. A REST API wrapper around the validation pipeline is a planned feature. The dependency is declared to signal intent and avoid a future breaking change to the dependency list.

---

## 16. `pytest` and `hypothesis` are runtime dependencies

**Decision:** `pytest` and `hypothesis` are currently listed in `[project.dependencies]` rather than `[project.optional-dependencies].dev`.

**Status:** Known issue. They should be moved to the `dev` extras to avoid installing test frameworks in production environments. Deferred to avoid disrupting the current development workflow.

---

## 17. `mcp://` URIs default to HTTPS; `mcp+http://` for explicit HTTP

**Decision:** `mcp://host/path` is converted to `https://host/path`. The `mcp+http://` scheme is provided for cases where plain HTTP is explicitly required.

**Rationale:** HTTPS is the secure default. Requiring an explicit opt-in for HTTP prevents accidental credential exposure over unencrypted connections.

---

## 18. No async support in the MCP client

**Decision:** The MCP client uses `httpx.Client` (synchronous) rather than `httpx.AsyncClient`.

**Rationale:** The CLI and current Python API are synchronous. Adding async would require async-aware callers throughout the pipeline. FastAPI integration (when implemented) will revisit this.

**Status:** Deferred until the FastAPI layer is built.
