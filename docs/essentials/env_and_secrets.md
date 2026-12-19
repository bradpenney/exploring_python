---
date: "2026-05-11 21:23"
title: "Managing Credentials in Python Automation Scripts"
description: "Load API keys, passwords, and tokens in Python automation from the environment, .env files, and secret stores: validated at startup, never hardcoded or logged."
---

# Environment Variables and Secrets

!!! tip "Part of Essentials"
    This is part of [Essentials](overview.md) — core Python patterns for working platform engineers.

The [Day One safety guide](../day_one/safety_guide.md) set the rule: never hardcode credentials. This article is the full pattern for following it: reading from environment variables, falling back gracefully, validating at startup, working with `.env` files, grouping everything into one config object, and keeping the values out of logs.

---

## Where You Might Have Seen This

The same pattern already runs in `bash`:

```bash title="Credentials in bash" linenums="1"
export DB_PASSWORD="$(vault kv get -field=password secret/myapp/db)"  # (1)!
./deploy.sh
```

1. The value comes from a secrets manager (HashiCorp Vault here), so it never appears in the script or in your shell history. Typing `export DB_PASSWORD="hunter2"` would write the password into `~/.bash_history`.

Continuous integration and delivery (CI/CD) systems do it too. GitHub Actions calls them "secrets" and GitLab calls them "CI/CD variables", but the mechanism is the same: the value is injected into the environment at runtime, and your script reads `$DB_PASSWORD` without ever seeing where it came from.

Docker Compose reads `.env` files. Kubernetes can expose a Secret as environment variables or as files in a mounted volume. The pattern is universal; Python adds a cleaner way to read and validate the values.

---

## Reading from the Environment

Python exposes the environment as a dictionary, `os.environ`, with three ways to read it:

```python title="Reading environment variables" linenums="1"
import os

api_key = os.environ["API_KEY"]          # (1)!
db_password = os.environ.get("DB_PASSWORD")  # (2)!
log_level = os.environ.get("LOG_LEVEL", "INFO")  # (3)!
```

1. `os.environ["API_KEY"]` raises `KeyError` if the variable isn't set. Use this for required variables: you want to fail immediately, not silently continue.
2. `os.environ.get("DB_PASSWORD")` returns `None` if the variable isn't set. Use for optional variables, or when you want to handle the missing case yourself.
3. `os.environ.get("LOG_LEVEL", "INFO")` returns `"INFO"` if `LOG_LEVEL` isn't set. Use for variables that have a sensible default.

---

## Fail Fast on Missing Required Credentials

A script that starts without its credentials and fails 30 steps later is painful to debug. Validate at startup:

```python title="Validate required environment variables" linenums="1"
import os
import sys

REQUIRED_VARS = [
    "API_KEY",
    "DB_HOST",
    "DB_PASSWORD",
]

def check_env():
    """Exit immediately if any required environment variables are missing."""
    missing = [var for var in REQUIRED_VARS if not os.environ.get(var)]
    if missing:
        print("✗ Missing required environment variables:")
        for var in missing:
            print(f"  {var}")
        sys.exit(1)

check_env()  # Call this before anything else in your script
```

Run this before you open database connections, before you import configuration, before you do anything. Missing credentials surface in the first second, not after a 45-second deploy sequence.

---

## The `.env` File Pattern

For local development, setting `export` for every variable before running a script is tedious. A `.env` file is the common solution, holding development values only:

```text title=".env" linenums="1"
API_KEY=sk-abc123
DB_HOST=localhost
DB_PASSWORD=devpassword
LOG_LEVEL=DEBUG
```

**Never commit `.env` to Git.** Add it to `.gitignore` before the file exists:

```text title=".gitignore" linenums="1"
.env
.env.*
!.env.example
```

The last line keeps one exception: a committed `.env.example` that lists every variable name with a placeholder value, so a new teammate knows what to set.

### Parsing a `.env` File Without a Library

For simple `KEY=value` files, you don't need `python-dotenv`:

```python title="Manual .env loading" linenums="1"
import os

def load_dotenv(path=".env"):
    """Load environment variables from a .env file.
    
    Does not override variables already set in the environment.
    """
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):  # (1)!
                    continue
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")  # (2)!
                key = key.strip()
                value = value.strip().strip('"').strip("'")  # (3)!
                if key and key not in os.environ:  # (4)!
                    os.environ[key] = value
    except FileNotFoundError:
        pass  # No .env file is fine; rely on actual environment

load_dotenv()
```

1. Skip blank lines and comments (lines starting with `#`).
2. `partition("=")` splits on the first `=` only, which handles values that contain `=` (like base64 tokens).
3. Strip surrounding quotes: `.env` files often quote values, and `os.environ` doesn't need them.
4. Don't override variables already set in the real environment, so CI/CD secrets take precedence over `.env`.

This parser deliberately stops there: it doesn't understand `export KEY=value`, multi-line values, escapes, or `${VAR}` expansion. The moment a `.env` file needs any of those, switch to `python-dotenv`.

### Using `python-dotenv`

If your project already has dependencies, `python-dotenv` is the most widely used library for this:

```bash title="Install python-dotenv" linenums="1"
pip install python-dotenv
```

```python title="python-dotenv usage" linenums="1"
from dotenv import load_dotenv
import os

load_dotenv()  # (1)!

api_key = os.environ["API_KEY"]
```

1. Finds the nearest `.env`, searching upward from the directory of the script that calls it (not the current directory, unless you pass `load_dotenv(find_dotenv(usecwd=True))`). Like the manual version, it doesn't override variables that are already set.

That's the full integration. `load_dotenv()` loads the file and populates `os.environ`. The rest of your code reads from `os.environ` normally, without needing to know about `python-dotenv`.

---

## Grouping Credentials Into a Config Object

As scripts grow, passing individual environment variables through function arguments gets messy. Group them:

```python title="Config object from environment" linenums="1"
import os
import sys
from dataclasses import dataclass, field


@dataclass
class Config:  # (1)!
    api_key: str = field(repr=False)  # (2)!
    db_host: str
    db_password: str = field(repr=False)
    log_level: str = "INFO"

    @classmethod
    def from_env(cls):
        """Load config from environment. Exits if required vars are missing."""
        missing = []
        for field in ["API_KEY", "DB_HOST", "DB_PASSWORD"]:
            if not os.environ.get(field):
                missing.append(field)
        if missing:
            print(f"✗ Missing: {', '.join(missing)}")
            sys.exit(1)

        return cls(
            api_key=os.environ["API_KEY"],
            db_host=os.environ["DB_HOST"],
            db_password=os.environ["DB_PASSWORD"],
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )


config = Config.from_env()
print(config)  # Config(db_host='db-01', log_level='INFO')
```

1. `@dataclass` generates `__init__`, `__repr__`, and comparison methods automatically, so code reads `config.api_key` instead of scattering `os.environ["API_KEY"]` through the codebase.
2. `field(repr=False)` leaves a field out of the generated `__repr__`, so printing or logging the whole config can't leak the secret fields. (`repr=False` without a default is fine even before fields that have defaults.)

Now your functions take a `config` object. Credentials live in one place, are validated once at startup, and travel as one object instead of loose strings in every function signature.

!!! warning "Environment variables are not a vault"

    Reading secrets from the environment keeps them out of your code, but the environment itself is readable in more places than it looks. Any process running as the same user (or as root) can read another's environment from `/proc/<pid>/environ`; every child process inherits it, including tools you call with `subprocess`; it can end up in crash reports and debug dumps; and `docker inspect` shows a container's environment in plain text. For high-value secrets, prefer files: a Kubernetes Secret mounted as a volume, or a file under `/run/secrets`, readable only by the service's user. Read the file at startup and pass the value on, without exporting it.

---

## What Not to Log

Most leaks are a print statement added while debugging:

```python title="❌ Logging secrets" linenums="1"
print(f"Connecting with key: {api_key}")      # ← in CI logs forever
print(f"Config: {vars(config)}")              # ← vars() ignores repr=False: dumps the password
import logging
logging.debug("Token: %s", token)            # ← debug logs get turned on in production
```

```python title="✅ Log the intent, not the value" linenums="1"
print("API key loaded")
print(f"Connecting to {config.db_host}")
print(f"Config loaded: {config}")             # repr=False fields stay out
```

`field(repr=False)` protects `print(config)` and `%s` formatting, but not `vars()`, `asdict()`, or an explicit `config.db_password`, so those never belong in a log line.

---

## Practice Exercises

??? question "Exercise 1: Validate and report"
    Write a `check_env()` function that takes a list of required variable names and a list of optional variable names. It should print a summary of which required vars are set, which are missing, and which optional vars were found. Exit with a non-zero code only if required vars are missing.

    ??? tip "Solution"

        ```python title="check_env with optional vars" linenums="1"
        def check_env(required, optional=None):
            optional = optional or []
            missing = [v for v in required if not os.environ.get(v)]

            for var in required:
                status = "✓" if os.environ.get(var) else "✗ MISSING"
                print(f"  {status}  {var}")
            for var in optional:
                status = "✓" if os.environ.get(var) else "  (not set)"
                print(f"  {status}  {var} (optional)")

            if missing:
                sys.exit(1)
        ```

??? question "Exercise 2: Mask a secret in output"
    Write a `mask(value)` function that returns the last 4 characters of a string with everything before it replaced by `*`. For example, `mask("sk-abc123def456")` returns `"***********f456"` (11 asterisks, then `f456`). This is useful for confirming *which* key was loaded without revealing it.

    ??? tip "Solution"

        ```python title="mask() function" linenums="1"
        def mask(value, show=4):
            if not value or len(value) <= show:
                return "***"
            return "*" * (len(value) - show) + value[-show:]

        print(f"API key: {mask('sk-abc123def456')}")
        # API key: ***********f456
        ```

        The key is 15 characters, so 11 are masked and the last 4 shown. The number of asterisks reveals the key's length; when even that matters, print a fixed `****` plus the suffix instead.

---

## Quick Recap

| Pattern | When to Use |
|:--------|:------------|
| `os.environ["VAR"]` | Required variable — fail fast if missing |
| `os.environ.get("VAR")` | Optional variable — handle `None` yourself |
| `os.environ.get("VAR", "default")` | Variable with a sensible fallback |
| `load_dotenv()` | Local development with a `.env` file |
| `@dataclass` + `from_env()` | Group credentials for scripts with multiple vars |
| `field(repr=False)` | Keep secret fields out of `print(config)` and logs |
| Secret files over env vars | High-value secrets: environment variables leak through `/proc` and child processes |
| Fail-fast validation at startup | Surface missing credentials immediately |

---

## What's Next

- **[Working with YAML](yaml.md)** — Reading, modifying, and generating Kubernetes manifests and other YAML configs

## Further Reading

### Official Documentation

- [`os.environ`](https://docs.python.org/3/library/os.html#os.environ) — The environment variable mapping
- [`dataclasses`](https://docs.python.org/3/library/dataclasses.html) — `@dataclass` decorator reference

### Libraries

- [`python-dotenv`](https://pypi.org/project/python-dotenv/) — the most widely used `.env` file library
- [`pydantic-settings`](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) — For larger projects that need type validation and settings management

### Exploring Linux

- [Variables and Quoting](https://linux.bradpenney.io/essentials/bash_variables/) — How environment variables work in Bash: `$VAR`, quoting rules, and `${VAR:-default}` patterns, the shell foundation this article builds on

### Exploring Computer Science

- [Client and Server: The Request/Response Lifecycle](https://cs.bradpenney.io/efficiency/web/client_server_request_response/) — Why the token never belongs in committed source: the client is untrusted, so credentials are supplied at runtime, not baked into code
