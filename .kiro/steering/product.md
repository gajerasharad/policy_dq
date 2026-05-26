---
inclusion: always
---

# Product Overview

Build a Python project that validates structured data files against configurable business and data-quality policies, and generates validation reports.

# Goals

- Validate input datasets against policy rules.
- Support configurable rule loading from multiple sources.
- Generate clear validation outputs for users and systems.
- Provide both a CLI and a reusable Python API.

# Supported Inputs

- CSV files
- JSON files

# Rule Sources

Validation rules must be loadable from:

- A local YAML rules file
- A local JSON rules file
- An MCP-backed source

# Validation Capabilities

The system must validate datasets against configurable rules, including:

- Business policy checks
- Data-quality checks

# Outputs

The system must generate:

- A console summary
- A JSON report
- A Markdown report

# CLI Behavior

- The CLI must accept an input dataset and a rule source.
- The CLI must exit with a non-zero status code when validation fails above a configurable severity threshold.

# Python API

Expose a Python API that:

- Can be used from tests
- Can be used from other Python modules
- Returns validation results in a structured form