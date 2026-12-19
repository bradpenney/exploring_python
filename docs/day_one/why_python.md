---
date: "2026-05-11 21:23"
title: "Why Python, Not Just Bash: A Practical Decision Framework"
description: "A practical decision framework for platform engineers: when to stay in bash, when to switch to Python, and what the real differences look like in practice."
---

# Why Python (Not Just Bash)

!!! tip "Part of Day One"
    This is part of [Day One: Python for Platform Engineers](overview.md).

A monitoring script that logs `Health check failed` and exits 1 has thrown away the one thing on-call needs: *why*. Was it a refused connection, an HTTP 500, or a timeout? The information existed when the check ran; the script reduced it to one bit.

That loss is the flip-over point this page is about. It isn't an argument against `bash`. It's a decision framework: what `bash` does best, where it starts to cost you, the signals that say switch, and what the switch buys in practice.

---

## What Bash Is Good At

Bash was built for one job: running commands and piping their output together. It's very good at that job.

```bash title="Bash at its best" linenums="1"
journalctl -u myapp --since "-10min" | grep -i timeout | tail -n 20
```

One line. Reads clearly. Does exactly what it says. Python would be six lines and harder to follow. Stay in `bash`.

Same for quick file operations, environment setup scripts, one-shot tasks you run manually. `bash` is the right tool.

To build that foundation before crossing over, [Bash Scripting Essentials](https://linux.bradpenney.io/essentials/bash_scripting/) covers the full scripting toolkit: functions, arguments, loops, and the patterns that hold up until they don't.

---

## Where Bash Starts to Cost You

The trouble starts when your script needs to **do something with the data** instead of just passing it along. Three cases come up again and again.

### Counting and grouping

Counting is where `bash` is still comfortable:

```bash title="Bash: counting errors from a log" linenums="1"
grep ERROR app.log | wc -l
```

That tells you how many. It doesn't tell you which component is producing them, whether the count is rising, or what the first one was. To get that in `bash`, you're writing `awk` or accumulating into associative arrays, and under pressure that usually means squinting at raw `grep` output instead.

### Handling failures per item

A loop over servers runs the same command everywhere:

```bash title="Bash: looping over servers" linenums="1"
for server in $(cat servers.txt); do
  ssh "$server" "systemctl is-active myapp"
done
```

When one server fails, what happens? The loop continues. How do you collect which ones failed? You're `grep`ping stderr, writing to temp files, or using subshell tricks. It works, but it gets ugly.

### Parsing structured data

For JSON (JavaScript Object Notation), `jq` handles a single query well:

```bash title="Bash: parsing JSON" linenums="1"
curl -s http://api/status | jq '.services[] | select(.healthy == false) | .name'
```

`jq` is powerful, but it's its own language. Nested conditions and multi-step transformations become hard to read and nearly impossible to test.

---

## The Flip-Over Point

These are rules of thumb, not laws. Reach for Python when your `bash` script hits any of them:

| Signal | Why it matters |
|:-------|:---------------|
| More than 3 levels of nested `if` | Logic is hard to follow and harder to test |
| You've written `awk` more than twice | You're reinventing Python's string parsing |
| You need to collect results across a loop | `bash` has no real data structures |
| Someone else needs to maintain this | Python is easier to read six months later |
| You want to test it | Testing `bash` needs extra tooling such as Bats; Python ships `unittest`, and `pytest` is a `pip install` away |
| The output needs to be structured | Python writes JSON with one call to `json.dumps()` |

---

## The Real Difference in Practice

The difference isn't syntax. It's how much of a failure survives into the code that has to react to it. Both versions below make the same check:

=== "Bash approach"

    ```bash title="Deploy check in bash" linenums="1"
    if ! curl -sf --retry 5 --max-time 5 -o /dev/null http://api.internal/health; then
      echo "Health check failed"
      exit 1
    fi
    ```

    `curl` does know what went wrong, and says so in its exit status: 7 for a refused connection, 28 for a timeout, 22 for an HTTP error (with `-f`). But the HTTP status itself is gone (`-w '%{http_code}'` can recover it), and the `if !` collapses all three into "failed". Branching on them means a `case "$?"` block whose numbers every reader has to look up.

=== "Python approach"

    ```python title="Deploy check in Python" linenums="1"
    import sys

    import requests

    try:
        resp = requests.get("http://api.internal/health", timeout=5)
        resp.raise_for_status()
    except requests.exceptions.Timeout:  # (1)!
        print("✗ Server did not respond within 5s")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print("✗ Server not reachable")
        sys.exit(1)
    except requests.exceptions.HTTPError as e:
        print(f"✗ Server returned {e.response.status_code}")
        sys.exit(1)
    ```

    1. Order matters. A timeout while *connecting* raises `ConnectTimeout`, which is a subclass of both `Timeout` and `ConnectionError`; Python runs the first `except` that matches, so `Timeout` goes first or connect timeouts get reported as "not reachable".

    Each failure arrives as a named exception carrying the details, so you can handle each case differently: log it, retry selectively, or notify on specific error types. (This version doesn't retry; the [health check](health_check.md) adds a polling loop.)

The `bash` version is faster to write. The Python version is faster to read when it fails.

---

## The Practical Rule

**Write it in `bash` first.** If you finish and it's short, with no nested loops or conditions, ship it as `bash`. It's the right tool. Google's [Shell Style Guide](https://google.github.io/styleguide/shellguide.html#when-to-use-shell) draws its line at 100 lines or any non-straightforward control flow; a lower line suits scripts that run unattended in production.

If you find yourself:

- Writing functions to compensate for missing data structures
- Parsing `awk` output with more `awk`
- Commenting every third line because it's not obvious what it does
- Avoiding tests because "it's just a `bash` script"

...rewrite it in Python. The rewrite is a one-time cost; the debugging it saves recurs every time the script fails.

---

## Practice Exercises

??? question "Exercise 1: Identify the flip-over point"
    Should this script stay in `bash` or be rewritten in Python? Explain your reasoning.

    ```bash title="deploy_check.sh" linenums="1"
    #!/bin/bash
    SERVICES=("api" "worker" "scheduler")
    FAILED=()

    for svc in "${SERVICES[@]}"; do
        if ! kubectl rollout status deployment/$svc -n production --timeout=30s 2>/dev/null; then
            FAILED+=("$svc")
        fi
    done

    if [ ${#FAILED[@]} -gt 0 ]; then
        echo "Failed: ${FAILED[*]}"
        exit 1
    fi
    echo "All services healthy"
    ```

    ??? tip "Solution"

        This is a good candidate for a rewrite. Signs:

        - **Collecting results across a loop:** works in `bash`, but gets harder to extend as requirements grow.
        - **No per-service failure details:** you know something failed, but not why or what the rollout output said (`2>/dev/null` throws the reason away).
        - **Hard to add features:** retry logic, per-service timeouts, or a Slack notification would take significantly more `bash`.

        The `bash` version is functional for its current scope. The Python version would be easier to extend and test.

??? question "Exercise 2: Decide for a one-liner"
    This one-liner counts pods that aren't Running. Rewrite it in Python. Then decide: was the rewrite worth it?

    ```bash title="count not-running pods" linenums="1"
    kubectl get pods -n production -o json \
      | jq '[.items[] | select(.status.phase != "Running")] | length'
    ```

    ??? tip "Solution"

        ```python title="equivalent Python" linenums="1"
        import json
        import subprocess

        result = subprocess.run(
            ["kubectl", "get", "pods", "-n", "production", "-o", "json"],
            capture_output=True, text=True, check=True, timeout=60,
        )
        pods = json.loads(result.stdout)
        not_running = [p for p in pods["items"] if p["status"]["phase"] != "Running"]
        print(len(not_running))
        ```

        `check=True` raises an error if `kubectl` fails (wrong context, expired credentials) instead of handing empty output to `json.loads()`, and `timeout=60` stops a hung API call from hanging the script.

        **Was the rewrite worth it?** Probably not for just the count. The `bash` version is shorter and clearer. Python wins when you also need the pod names, restart counts, or per-pod status, where `jq` gets unwieldy for multi-field output.

## Quick Recap

The decision in one table:

| Situation | Stay in `bash` | Switch to Python |
|:----------|:--------------|:-----------------|
| Running commands, piping output | ✓ | |
| One-liners and quick operations | ✓ | |
| Counting, grouping, summarizing results | | ✓ |
| Handling failures per item in a loop | | ✓ |
| Parsing structured JSON or YAML | | ✓ |
| Script needs to be testable | | ✓ |
| Someone else needs to maintain it | | ✓ |

## What's Next

The rest of Day One is specific tasks where Python is the right call, each one self-contained:

- **[Is It Still Up?](health_check.md)** — Health checking during a redeploy
- **[What Just Broke?](parsing_logs.md)** — Parsing logs to understand failures
- **[Did the Config Change?](comparing_configs.md)** — Config comparison after a deploy
- **[Run This Everywhere](run_everywhere.md)** — Fleet-wide checks
- **[My Bash Script Is Getting Out of Hand](wrapping_bash.md)** — Migrating an unwieldy `bash` script

---

## Further Reading

### Official Documentation

- [`subprocess` module](https://docs.python.org/3/library/subprocess.html) — Running shell commands from Python
- [`requests` library](https://requests.readthedocs.io/) — HTTP in Python, used in the health check example

### Perspective

- [Google Shell Style Guide](https://google.github.io/styleguide/shellguide.html) — When Google uses shell scripts and when they don't; the same decision framework applied at scale

### Exploring Linux

- [Bash Scripting Essentials](https://linux.bradpenney.io/essentials/bash_scripting/) — The full bash scripting foundation: if you haven't hit these limits yet, start here first

