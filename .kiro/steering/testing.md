---
inclusion: always
---

# Testing Strategy

- **Framework**: `pytest`
- **Test layout**:
  - `tests/unit/` - Fast, isolated tests for individual modules
  - `tests/integration/` - End-to-end and cross-module tests
- **Coverage goal**: Maintain strong coverage for core validation and reporting logic

When adding new features, include:
- Unit tests in `tests/unit/` for isolated logic
- Integration tests in `tests/integration/` for full workflows and module interaction