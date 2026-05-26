---
inclusion: always
---

# Technology Stack

## Runtime & Dependencies

- **Python version**: 3.11+
- **Package manager**: `uv` for project and dependency management
- **Virtual environments**: Managed by `uv` (use `uv run` for isolated commands)

## Core Frameworks

| Component | Technology | Key Considerations |
|-----------|------------|-------------------|
| CLI | Click | Keep CLI thin; delegate business logic to internal modules |
| API | FastAPI | Use async where appropriate; leverage dependency injection |

## Code Quality Standards

- **Type hints**: Required throughout the codebase (PEP 484)
- **Linting**: Enabled (configure via `pyproject.toml` or `.flake8`)
- **Formatting**: Use consistent formatting (consider `ruff`)