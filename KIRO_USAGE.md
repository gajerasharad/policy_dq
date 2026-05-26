# Kiro Usage Guide

Documents how Kiro was used to build this project — which features were used, what worked well, where manual intervention was needed, and guidance for future sessions.

---

## How the Spec Feature Was Used

The entire project was built using Kiro's **Spec mode** with a single spec:

**Spec:** `policy-driven-data-quality-validator`
(`.kiro/specs/policy-driven-data-quality-validator/`)

### Workflow

The spec followed the standard three-phase flow:

1. **Requirements** (`requirements.md`) — 20 requirements covering all six rule types, three report formats, CLI commands, Python API, MCP integration, severity thresholds, and rule schema validation. Each requirement was written as a user story with numbered acceptance criteria.

2. **Design** (`design.md`) — Translated requirements into a concrete architecture: the linear pipeline (rule loading → parsing → validation → reporting), module dependency graph, all data models as frozen dataclasses, the JSON report schema, and 11 correctness properties for property-based testing with Hypothesis.

3. **Tasks** (`tasks.md`) — 15 top-level tasks broken into subtasks, each referencing specific requirement numbers for traceability. Tasks were organized in dependency waves so each layer was fully implemented and tested before the next layer depended on it.

### What the Spec Drove

- The full module structure (`parsers/`, `validators/`, `reporters/`, `rules/`, `mcp/`)
- All six validator modules and the engine dispatch table
- The frozen dataclass model design and `str, Enum` serialization choice
- The result-object error handling pattern (`ParseError`, `RuleLoadError` as return values)
- The 11 Hypothesis property tests and the strategies in `tests/strategies.py`
- The `summarize` CLI command (added as Requirement 18 after the initial requirements pass)

---

## Requirements Change: CLI `summarize` Command

The `summarize` command was **not in the original requirements**. It was added as **Requirement 18** after the initial requirements phase, before implementation began.

**What changed:** A new user story was added — "As a data engineer, I want a `policy-dq summarize` command, so that I can re-display the summary of a previously generated JSON report without re-running validation." Three acceptance criteria were defined covering valid report parsing, file-not-found errors, and invalid JSON report errors.

**Impact on design:** The design was updated to add the `summarize` command to `cli.py`. Because the JSON report schema was already fully defined (Requirement 15), the `summarize` command could reconstruct a `ValidationResult` from the report file. Deserialization logic (`_parse_report`, `_parse_violations`) was placed in `cli.py` rather than promoted to the model layer, since it was only needed in one place.

**Impact on tasks:** Task 12.1 was updated to include the `summarize` command. Integration test task 13.4 (`test_cli_summarize.py`) was added.

---

## Steering Files

Six steering files were created in `.kiro/steering/`. All use `inclusion: always` except `typecheck.md`.

### `product.md` — `inclusion: always`

**Purpose:** Keeps Kiro anchored to the product goals across every session. Defines supported inputs (CSV, JSON), rule sources (YAML, JSON, MCP), output formats (console, JSON, Markdown), and the requirement for both a CLI and a Python API.

**Why created:** Without this, Kiro could drift toward over-engineering or adding features outside scope. This file acts as a constant reminder of what the product is and is not.

### `structure.md` — `inclusion: always`

**Purpose:** Defines the folder layout, module boundaries, naming conventions, and explicit rules for AI assistants (e.g., "no business logic in `cli.py`", "always check existing modules before creating new code").

**Why created:** The most common failure mode for AI-assisted development is boundary violations — logic ending up in the wrong module. This file prevents that by making the rules explicit and always-present in context.

### `tech.md` — `inclusion: always`

**Purpose:** Specifies Python 3.11+, `uv` as the package manager, Click for CLI, FastAPI for the future API layer, and code quality standards (type hints required, ruff for linting/formatting).

**Why created:** Ensures Kiro always uses the right tools and doesn't introduce alternative package managers, frameworks, or skip type annotations.

### `testing.md` — `inclusion: always`

**Purpose:** Specifies pytest as the framework, the `tests/unit/` and `tests/integration/` layout, and the expectation that new features include both unit and integration tests.

**Why created:** Without explicit testing guidance, Kiro tends to write implementation code without tests, or puts all tests in a flat directory. This file enforces the layout and coverage expectations.

### `security.md` — `inclusion: always`

**Purpose:** Mandates that secrets go in `.env`, never in source code. Requires `.env` in both `.gitignore` and `.kiroignore`. Specifies `python-dotenv` for runtime loading and prohibits logging credential values.

**Why created:** The MCP integration requires API keys. This file ensures Kiro never hardcodes credentials and always follows the environment variable pattern — enforced in `mcp/auth.py` and `mcp/client.py`.

### `typecheck.md` — `inclusion: fileMatch` (`**/*.py`)

**Purpose:** Enforces full PEP 484 type annotations on all public functions and methods, prefers built-in collection types, discourages `Any`, and reinforces single-responsibility and clean code standards.

**Why created:** Set to `fileMatch` rather than `always` because it's only relevant when editing Python files. Keeps the context focused — type checking guidance is loaded when working on `.py` files, not when editing YAML rules or Markdown docs.

---

## Hooks

Three hooks were created in `.kiro/hooks/`.

### `ruff-lint-format-on-save.kiro.hook`

**Trigger:** `fileEdited` on `**/*.py`
**Action:** `runCommand` — `uv run ruff check . && uv run ruff format --check .`

**Why created:** Provides immediate lint and formatting feedback every time a Python file is saved. Catches issues (unused imports, style violations, formatting drift) at the point of edit rather than at commit time or CI. The `--check` flag on `ruff format` reports formatting issues without auto-fixing, keeping the developer in control.

### `unit-tests-on-save.kiro.hook`

**Trigger:** `fileEdited` on `src/**/*.py` and `tests/unit/**/*.py`
**Action:** `runCommand` — `pytest tests/unit/ -q`

**Why created:** Runs the unit test suite automatically whenever source or unit test files change. The fast feedback loop is especially valuable during the validator implementation phase, where small logic changes can break multiple tests. Scoped to `tests/unit/` only (not integration tests) to keep the feedback cycle fast.

### `sync-markdown-docs.kiro.hook`

**Trigger:** `userTriggered`
**Action:** `askAgent` — prompts Kiro to review recent source changes and update README.md, DECISIONS.md, and KIRO_USAGE.md if needed.

**Why created:** Documentation drift is a common problem in AI-assisted projects — the code evolves but the docs don't. This hook makes doc sync a deliberate, one-click action. It's `userTriggered` rather than `fileEdited` to avoid noisy doc-update prompts on every save; the developer triggers it when they know a meaningful change has been made.

---

## MCP Integration

### Configuration

MCP is configured in `.kiro/settings/mcp.json` with a single server:

```json
{
  "mcpServers": {
    "fetch": {
      "command": "uvx",
      "args": ["mcp-server-fetch"],
      "disabled": false
    }
  }
}
```

The `mcp-server-fetch` server provides HTTP fetch capability, used during development to retrieve external documentation and reference material.

### How MCP Is Used in the Product

The product itself supports MCP-backed rule sources via `mcp://` URIs. This is implemented in `src/policy_dq/mcp/`:

- `mcp/auth.py` — reads `MCP_API_KEY` and `MCP_ENDPOINT_URL` from environment variables via `python-dotenv`
- `mcp/client.py` — converts `mcp://` URIs to HTTPS, fetches rule definitions via `httpx`, enforces the security contract (no credentials in CLI args)

The MCP client is lazily imported in `rules/loader.py` so the rest of the pipeline works without MCP dependencies. Required environment variables are documented in `.env.example`.

---

## Where Kiro Accelerated Development

**Boilerplate-heavy modules:** The six validator modules (`required_field`, `type_check`, `regex_rule`, `numeric_range`, `uniqueness`, `cross_field`) follow an identical interface — `check_*(record, rule) -> list[Violation]`. Kiro generated all six consistently and correctly from the spec, saving significant repetitive work.

**Frozen dataclass models:** The full `models.py` — 10 dataclasses, 2 enums, a type alias, and computed properties — was generated correctly in one pass from the design spec, including the `str, Enum` inheritance pattern and `SEVERITY_ORDER` dict.

**Property-based test strategies:** The 15 Hypothesis strategies in `tests/strategies.py` and the 11 property tests in `tests/unit/test_properties.py` were generated from the design document's correctness properties section. Writing these by hand would have been the most time-consuming part of the test suite.

**Reporter modules:** All three reporters (console, JSON, Markdown) were generated with correct I/O error handling, the `{input_stem}_report_{timestamp}` filename pattern, and cross-platform filename safety (`:` → `-` in timestamps).

**MCP security hardening:** The `sys.argv` pre-flight scan for credential flags and the `mcp+http://` vs `mcp://` URI scheme handling were generated correctly from the security requirements without needing manual correction.

**Integration tests:** The four integration test files (`test_validate_csv_flow.py`, `test_validate_json_flow.py`, `test_cli_validate.py`, `test_cli_summarize.py`) were generated with realistic sample data and correct exit code assertions.

---

## Where Kiro Was Overridden or Corrected

### `.kiroignore` — Manual Fix in Vibe Mode

**Issue:** During spec execution, Kiro got stuck trying to create or update `.kiroignore` as required by the `security.md` steering rule. The execution stalled and could not proceed from spec mode.

**Fix:** Switched from spec mode to **vibe mode** and manually created the `.kiroignore` file with the required `.env` entry. After the fix, switched back to continue spec execution.

**Lesson:** `.kiroignore` is a Kiro-internal file. Kiro cannot reliably write to it from within a spec task because the file affects what Kiro itself can see. Manual intervention in vibe mode is the correct workaround.

### `summarize` Command Requirements — Manual Requirement Addition

**Issue:** The initial requirements pass did not include the `summarize` command. It was identified as a missing capability after reviewing the requirements document.

**Fix:** Manually edited `requirements.md` to add Requirement 18 with three acceptance criteria before implementation began. The design and tasks were then updated by Kiro to reflect the new requirement.

**Lesson:** Kiro generates requirements from the initial prompt but does not always identify all implied CLI commands. Review the requirements document before approving it and moving to design.

---

## Tips for Future Sessions

- **Always review requirements before approving.** Kiro generates a solid first pass but may miss implied commands or edge cases. The `summarize` command was caught this way.

- **Use vibe mode for Kiro-internal file issues.** If a spec task stalls on `.kiroignore`, `.gitignore`, or other meta-files, switch to vibe mode, fix the file manually, and return to spec mode.

- **Trigger `sync-markdown-docs` after significant changes.** The hook prompts Kiro to review and update README.md, DECISIONS.md, and KIRO_USAGE.md. Run it after adding new CLI commands, changing module structure, or updating rule types.

- **The `typecheck.md` steering file activates on `.py` files.** It will be in context whenever you edit Python source. If you see unexpected type annotation suggestions, this is why.

- **MCP credentials go in `.env` only.** The `security.md` steering rule and the `mcp/client.py` pre-flight check enforce this. Never pass `MCP_API_KEY` as a CLI argument — the client will reject it.

- **Optional tasks are marked with `*` in `tasks.md`.** Several unit test tasks were marked optional for MVP speed. They are worth completing before adding new features to maintain coverage.
