# policy-dq

Validate structured data files against configurable business and data-quality policy rules.

## Overview

`policy-dq` is a Python 3.11+ library and CLI tool that validates CSV and JSON input files against configurable policy rules loaded from local YAML/JSON files or MCP-backed sources. It generates structured validation reports (console summary, JSON, Markdown) and supports severity-threshold-based pass/fail behavior.

## Installation

```bash
uv pip install -e .
```

### For windows

```bash
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

```bash
.\.venv\Scripts\Activate.ps1
```

## Quick Start

### CLI Usage

Run commands via `uv run` (recommended — no activation needed):

```powershell
uv run policy-dq validate data.csv --rules rules.yaml
```

Alternatively, activate the virtual environment first and then call `policy-dq` directly:

```powershell
uv sync
.venv\Scripts\Activate.ps1   # Windows
# source .venv/bin/activate  # macOS/Linux
policy-dq validate data.csv --rules rules.yaml
```

**Validate a file against a rules source:**

```powershell
uv run policy-dq validate data.csv --rules rules.yaml
```

Write JSON and Markdown reports to a directory:

```powershell
uv run policy-dq validate data.csv --rules rules.yaml --output-dir ./reports
```

Set the severity threshold (default: `error`):

```powershell
uv run policy-dq validate data.csv --rules rules.yaml --severity-threshold warning
```

Use an MCP-backed rule source:

```powershell
uv run policy-dq validate data.csv --rules mcp://my-rule-source
```

**Re-display the summary from a previously generated report:**

```powershell
uv run policy-dq summarize reports/report.json
```

#### Exit codes

| Code | Meaning |
|------|---------|
| `0`  | Validation passed (no violations at or above the severity threshold) |
| `1`  | Validation failed, or an error occurred (bad input file, missing rules, etc.) |

### Python API

```python
from policy_dq import load_rules, load_data, validate, generate_reports

# Load rules and data
rules = load_rules("rules.yaml")
dataset = load_data("data.csv")

# Validate
result = validate(dataset, rules)
print(f"Validation {'passed' if result.passed else 'failed'}")

# Write JSON and Markdown reports
generate_reports(result, output_dir="./reports")
```

## Supported Inputs

| Format | Extension |
|--------|-----------|
| CSV    | `.csv`    |
| JSON   | `.json`   |

## Rule Sources

| Source      | Example                        |
|-------------|--------------------------------|
| YAML file   | `rules.yaml`                   |
| JSON file   | `rules.json`                   |
| MCP URI     | `mcp://my-rule-source`         |

## Outputs

| Output           | When generated                          |
|------------------|-----------------------------------------|
| Console summary  | Always (printed to stdout)              |
| JSON report      | When `--output-dir` is provided         |
| Markdown report  | When `--output-dir` is provided         |

## Documentation

- See `DECISIONS.md` for architectural decisions
- See `KIRO_USAGE.md` for Kiro-specific guidance
- See `sample_data/` and `sample_rules/` for example inputs

## Development

Run tests:

```powershell
uv run pytest
```

Run linting and formatting:

```powershell
uv run ruff check .
uv run ruff format .
```

Type checking:

```powershell
uv run mypy src/
```
