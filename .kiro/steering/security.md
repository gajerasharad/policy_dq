---
inclusion: always
---

# Security

## Secrets and Credentials

- All secrets, credentials, API keys, and sensitive data must be stored in a `.env` file.
- Never hardcode secrets or credentials in source code.
- `.env` must be listed in both `.gitignore` and `.kiroignore` to prevent accidental exposure.

## Required Ignore Entries

Ensure the following are present:

**.gitignore**
```
.env
```

**.kiroignore**
```
.env
```

## General Rules

- Load secrets at runtime using environment variables (e.g., `os.environ` or `python-dotenv`).
- Never log or print secret values.
- Use `.env.example` to document required environment variables without real values.