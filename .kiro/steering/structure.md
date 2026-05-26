---
inclusion: always
---

# Project Structure

## Folder Layout

```text
policy_dq/
  src/policy_dq/
    __init__.py
    cli.py
    models.py
    parsers/
    validators/
    reporters/
    rules/
    mcp/
  tests/
    unit/
    integration/
  sample_data/
  sample_rules/
  README.md
  DECISIONS.md
  KIRO_USAGE.md
```

## Module Boundaries

### src/policy_dq

Core application package. All source code lives here.

### cli.py

Contains the CLI entrypoint and command wiring.
**Rule for AI assistants**: Keep CLI logic thin. Delegate all business logic to internal modules. The CLI should only handle argument parsing, configuration, and calling the appropriate module functions.

### models.py

Defines shared data models, typed structures, and validation result objects.
**Rule for AI assistants**: This is the single source of truth for data structures. Always check here before creating new types or modifying existing ones.

### parsers/

Handles loading and parsing supported input files.

- CSV parsing
- JSON parsing

### validators/

Contains validation logic that applies business and data-quality rules to parsed datasets.
**Rule for AI assistants**: Validation logic should be here, not in cli.py or models.py.

### reporters/

Generates output reports.

- Console summary formatting
- JSON report generation
- Markdown report generation

### rules/

Handles rule loading and normalization from local sources.

- YAML rules files
- JSON rules files

### mcp/

Handles integration with MCP-backed rule sources.
**Rule for AI assistants**: MCP-specific logic should be isolated here. Keep it separate from core validation logic.

## Naming Rules

- Use `snake_case` for files, functions, and variables.
- Use `PascalCase` for classes.
- Use descriptive module names based on responsibility.
- Keep one clear responsibility per module.
- **Rule for AI assistants**: Avoid placing business logic directly in `cli.py`. Always delegate to appropriate modules.

## Test Layout Expectations

### tests/unit/

Contains fast, isolated tests for individual modules and functions.

Examples:

- parser behavior
- rule loading
- validator logic
- report generation

### tests/integration/

Contains end-to-end and multi-module tests.

Examples:

- CLI execution
- full validation flows
- rule loading with real sample files
- MCP-backed rule source integration

## Sample Assets

### sample_data/

Stores example CSV and JSON input files for local testing and demos.

### sample_rules/

Stores example YAML and JSON rule files for local testing and demos.

## Project Documents

### README.md

Primary project overview, setup, and usage instructions.

### DECISIONS.md

Records important architectural and implementation decisions.

### KIRO_USAGE.md

Documents how Kiro should be used with this project and any project-specific guidance.

## AI Assistant Guidelines

When working with this codebase:

1. **Always check existing modules first** - Before creating new code, check if functionality exists in parsers/, validators/, reporters/, or rules/

2. **Respect module boundaries** - Don't put business logic in cli.py. Don't mix concerns.

3. **Use existing patterns** - The project follows a clear separation: parsers → validators → reporters 