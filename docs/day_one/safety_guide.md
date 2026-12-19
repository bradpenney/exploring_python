---
date: "2026-05-11 21:23"
title: "The Don't Do This Guide: Python Automation Safety Rules"
description: "Safety rules for Python automation: no hardcoded credentials, no shell injection, check every exit code, build dry-run first, never swallow exceptions."
---

# The "Don't Do This" Guide

!!! tip "Part of Day One"
    This is part of [Day One: Python for Platform Engineers](overview.md).

Automation is force multiplication. That's the point, and it's also the risk. A `bash` one-liner with a bug affects one run. A Python script with a bug that loops over your fleet affects every server it touches before anyone catches it.

These are the rules that keep automation bugs from becoming incidents: one principle, then six specific habits, each shown as the mistake and its fix.

---

## The Golden Rule

**Automation magnifies mistakes. Test on one before you run on all.**

No exceptions. Before you run a new script against production:

1. Run it with `--dry-run` to see what it would do
2. Run it against one non-critical target
3. Verify the result manually
4. Then run it at scale

This sounds like it slows you down. It doesn't. Cleaning up a fleet-wide mistake takes far longer than testing on one server.

---

## Don't Put Credentials in Your Script

The most common mistake is also the most permanent:

```python title="❌ Never do this" linenums="1"
db_password = "hunter2"
api_key = "sk-a8f3c..."
```

Scripts get committed to Git, and Git history keeps everything. Even if you delete the file, the credential is in the history; even if the repository is private, it may not always be. A credential that was ever committed is compromised: rotate it, because rewriting history doesn't reach the clones and forks that already have it.

Your script should read from the environment, and the environment should be filled from a secrets manager at runtime, not by typing the value into your shell, where it lands in your shell history:

```bash title="✅ Retrieve from a secrets manager at runtime" linenums="1"
# HashiCorp Vault
export DB_PASSWORD=$(vault kv get -field=password secret/myapp/db)

# AWS Secrets Manager
export DB_PASSWORD=$(aws secretsmanager get-secret-value \
  --secret-id myapp/db-password --query SecretString --output text)

python deploy.py
```

For the full pattern (reading from `os.environ`, fail-fast validation, `.env` files for local development), see **[Environment Variables and Secrets](../essentials/env_and_secrets.md)**.

---

## Don't Use `shell=True` With Variables You Didn't Control

`shell=True` hands the whole string to a shell, metacharacters and all:

```python title="❌ Shell injection risk" linenums="1"
namespace = input("Enter namespace: ")
subprocess.run(f"kubectl get pods -n {namespace}", shell=True)
```

If `namespace` is `myapp; rm -rf ~`, the shell runs `kubectl` and then deletes your home directory. Shell injection in automation tools is real, and the input doesn't have to come from `input()`: an environment variable, a file, or an API response is just as uncontrolled.

```python title="✅ Always use list form" linenums="1"
namespace = input("Enter namespace: ")
subprocess.run(["kubectl", "get", "pods", "-n", namespace])
```

In list form, each argument is passed directly to the process. No shell is involved, and shell metacharacters are treated as literal text. The list form still passes the value through unchecked, so validate input that controls *what* gets touched (an allow-list of namespaces, for example).

---

## Don't Ignore Return Codes

`subprocess.run()` does not raise an error when a command fails; it just records the exit code:

```python title="❌ Ignoring failure" linenums="1"
subprocess.run(["kubectl", "apply", "-f", "manifests/"])
subprocess.run(["kubectl", "rollout", "status", "deployment/myapp"])
# If apply failed, the script carries on as if it hadn't
```

```python title="✅ Check return codes" linenums="1"
result = subprocess.run(
    ["kubectl", "apply", "-f", "manifests/"],
)
if result.returncode != 0:
    print("✗ Apply failed; stopping deploy")
    sys.exit(result.returncode)
```

Or pass `check=True`, which raises `subprocess.CalledProcessError` on any non-zero exit, or use the `run()` wrapper from [My Bash Script Is Getting Out of Hand](wrapping_bash.md), which handles this for you.

---

## Don't Print Credentials to stdout

A debugging line is the usual way a secret reaches a log:

```python title="❌ Leaking credentials to logs" linenums="1"
print(f"Connecting to database with password: {db_password}")
```

Continuous integration and delivery (CI/CD) logs are stored, shared, and searchable. Log what you're connecting to, not the credential itself. This applies to passwords, application programming interface (API) keys, tokens, and anything that came from a secrets store. The same goes for command lines: an argument like `--password=...` is visible to every user on the machine through `ps` and `/proc/<pid>/cmdline` for as long as the process runs.

---

## Always Build the `--dry-run` Flag First

Before you write the code that does the thing, write the code that prints what it would do. In this pattern, `servers` and `restart_service()` stand for your own inventory and action:

```python title="Dry-run pattern" linenums="1"
import click

@click.command()
@click.option("--dry-run", is_flag=True, help="Print actions without executing them")
def main(dry_run):
    for server in servers:
        if dry_run:
            print(f"[DRY RUN] Would restart myapp on {server}")
        else:
            restart_service(server, "myapp")

if __name__ == "__main__":
    main()
```

If you're not sure a script is correct, `--dry-run` is how you check. Make it the first thing you add to any automation script that changes state, then run it for real on one server before the fleet.

---

## Don't Swallow Exceptions Silently

A bare `except` that passes is the quietest way to break a script:

```python title="❌ Silent exception" linenums="1"
try:
    result = requests.get(url)
    data = result.json()
except Exception:
    pass  # Everything is fine (it isn't)
```

This hides failures. The script continues as if nothing happened, and the debugging starts later, at whichever downstream step produced the wrong result. (Without a `timeout`, `requests.get()` can also wait forever.)

```python title="✅ At minimum, log what failed" linenums="1"
import sys

import requests

try:
    result = requests.get(url, timeout=5)
    result.raise_for_status()
    data = result.json()
except requests.exceptions.Timeout:  # (1)!
    print(f"✗ {url} did not respond within 5s")
    sys.exit(1)
except requests.exceptions.ConnectionError as e:
    print(f"✗ Could not connect to {url}: {e}")
    sys.exit(1)
except requests.exceptions.HTTPError as e:
    print(f"✗ {url} returned {e.response.status_code}")
    sys.exit(1)
except requests.exceptions.JSONDecodeError:  # (2)!
    print(f"✗ {url} returned something that isn't JSON")
    sys.exit(1)
```

1. `Timeout` comes first: a timeout while connecting is also a `ConnectionError`, and Python runs the first `except` that matches.
2. A 200 response can still carry an HTML error page from a proxy. Without this branch, `.json()` would crash with a traceback instead of a message.

Catch specific exceptions. Handle each one explicitly. If you can't recover, exit with a non-zero code and a useful message.

---

## Practice Exercises

??? question "Exercise 1: Audit a script for security problems"
    Identify all the security problems in this script and describe how to fix each one.

    ```python title="audit_this.py — find the problems" linenums="1"
    import subprocess

    API_KEY = "sk-9f3a21b..."
    DB_URL = "postgres://admin:password123@db.prod.internal:5432/mydb"

    def deploy(env):
        subprocess.run(
            f"kubectl set env deployment/myapp API_KEY={API_KEY} -n {env}",
            shell=True
        )
        print(f"Deployed to {env} with key: {API_KEY}")

    deploy(input("Enter environment: "))
    ```

    ??? tip "Solution"

        Six problems:

        1. **Hardcoded `API_KEY`:** read it from the environment (`os.environ["API_KEY"]`), filled from a secrets manager, and rotate the key, since it's already in Git history.
        2. **Hardcoded `DB_URL` with credentials:** the same fix. (It isn't even used, but it's still leaked.)
        3. **`shell=True` with string interpolation:** `API_KEY` and `env` are pasted into a shell string, an injection risk if either contains shell metacharacters. Use the list form.
        4. **The key on a command line:** even in list form, `API_KEY=...` as an argument is visible to every user on the host through `ps` while `kubectl` runs. And `kubectl set env` mutates the live Deployment imperatively. Store the key in a Kubernetes Secret, reference it from the manifest with `secretKeyRef`, and deploy the manifest.
        5. **Credential printed to stdout:** `print(f"...key: {API_KEY}")` leaks the key to CI/CD logs.
        6. **`env` comes from `input()`:** a user-controlled string goes straight into a shell command. Validate it against an allow-list (`click.Choice(["staging", "production"])` does this).

??? question "Exercise 2: Add dry-run to an existing function"
    Add `--dry-run` support to this script using `click`.

    ```python title="restart.py — add dry-run" linenums="1"
    import subprocess

    def restart_on_server(server, service):
        subprocess.run(["ssh", server, "systemctl", "restart", service])

    servers = ["web-01.prod", "web-02.prod", "web-03.prod"]
    for s in servers:
        restart_on_server(s, "nginx")
    ```

    ??? tip "Solution"

        ```python title="restart.py — with dry-run" linenums="1"
        import subprocess

        import click

        def restart_on_server(server, service):
            subprocess.run(
                ["ssh", "-o", "BatchMode=yes", server, "sudo", "systemctl", "restart", service],
                check=True,  # (1)!
                timeout=60,
            )

        @click.command()
        @click.option("--dry-run", is_flag=True, help="Print actions without executing them")
        def main(dry_run):
            servers = ["web-01.prod", "web-02.prod", "web-03.prod"]
            for server in servers:
                if dry_run:
                    print(f"[DRY RUN] Would restart nginx on {server}")
                else:
                    restart_on_server(server, "nginx")

        if __name__ == "__main__":
            main()
        ```

        1. While fixing the script, fix the other habits too: `check=True` stops at the first failed restart instead of carrying on to the next server, `timeout=60` keeps a hung host from stalling the loop, and `BatchMode=yes` makes SSH fail rather than wait at a password prompt. (Restarting a service needs root, hence `sudo`, which should be scoped to that one command in `sudoers`.)

## Quick Reference

The six rules in one table:

| Rule | Why |
|:-----|:----|
| No hardcoded credentials | Git history keeps everything; use environment variables and a secrets manager, and rotate anything ever committed |
| No `shell=True` with variables | Shell injection is a real attack vector |
| Always check return codes | Silent failures cascade into bigger failures |
| Never log credentials, or pass them as arguments | CI logs are stored and searchable; `ps` shows every command line |
| `--dry-run`, then one server, then the fleet | Automation magnifies mistakes |
| Never swallow exceptions | Silent failures are the hardest to debug |

## What's Next

Day One gave you working scripts. Essentials makes them maintainable.

The gap between "it works on my machine" and "my team can run this in production" comes down to a few patterns: loading credentials cleanly without `.env` files scattered everywhere, and reading and modifying the YAML (YAML Ain't Markup Language) that describes your infrastructure.

Start here:

- **[Environment Variables and Secrets](../essentials/env_and_secrets.md)** — loading credentials at runtime from environment variables and secret stores, without hardcoding or `.env` sprawl
- **[Working with YAML](../essentials/yaml.md)** — reading, modifying, and generating Kubernetes manifests programmatically

---

## Further Reading

### Security References

- [OWASP Command Injection](https://owasp.org/www-community/attacks/Command_Injection) — Why `shell=True` with untrusted input is dangerous
- [Python `subprocess` security considerations](https://docs.python.org/3/library/subprocess.html#security-considerations) — Official docs on the `shell=True` risk

### Tools

- [`python-dotenv`](https://pypi.org/project/python-dotenv/) — Load environment variables from a `.env` file during development; never commit the `.env` file itself
- [`click`](https://click.palletsprojects.com/) — building command-line tools with `--dry-run` and other flags

### Exploring Linux

- [Linux Safety Guide](https://linux.bradpenney.io/day_one/safety_guide/) — The same safety mindset applied to Linux commands: read before you write, understand before you run

