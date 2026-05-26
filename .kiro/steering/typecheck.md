---
inclusion: fileMatch
fileMatchPattern: '**/*.py'
---

# Type Checking and Code Quality

## Type Hints

- All public functions, methods, and class attributes must have explicit type annotations.
- Prefer built-in collection types: `list`, `dict`, `tuple`, `set`.
- Avoid `Any` unless absolutely necessary.
- Use `TypedDict`, `Protocol`, `Literal`, and `Enum` where they improve clarity.
- Use `Optional` only when `None` is a valid value.
- Validate types at boundaries: CLI input, file parsing, and external integrations.

## Code Quality

- Keep functions small and focused on one responsibility.
- Prefer clear data models over deeply nested dictionaries.
- Avoid business logic inside CLI handlers.
- Raise specific exceptions instead of generic ones.
- Keep parsing, validation, reporting, and rule-loading responsibilities separated by module.
- Remove unused imports, variables, and dead code.
