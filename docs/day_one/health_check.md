---
date: "2026-05-11 21:23"
title: "Is It Still Up? Health Checking During Redeploys"
description: "Write a Python health-check poller that distinguishes connection errors from HTTP errors, handles timeouts, and exits cleanly for use in deployment pipelines."
---

# Is It Still Up?

<!-- PATHWAY_ROADMAP:START -->
<div class="pathway-pills" markdown>
:material-map-marker-path: <span class="pathway-pills__label">Part of a deep dive:</span> [Day One Task Scripts](health_check.md){: .pathway-pill }
</div>

??? abstract ":material-map-legend: Consult the map"

    <div class="grid cards" markdown>

    -   :material-language-python: __Day One Task Scripts__ — step 1 of 5

        ---

        ← *(first step)* · **you are here** · [What Just Broke?](parsing_logs.md) →

        [Start the deep dive →](health_check.md)

    </div>
<!-- PATHWAY_ROADMAP:END -->

Mid-deploy, traffic has cut over to the new pods and the old ones are terminating. The next step of the pipeline should wait until the application programming interface (API) is healthy again, and no longer. The options are to sit there hitting refresh, write a `curl` loop in `bash`, or write a poller that reports what it saw.

This is where Python earns its place. `curl` can poll; what it can't easily do is tell the pipeline log *why* each check failed. This page builds that poller, runs it, teaches it to read a JSON body, and wires it into a deploy script.

---

## The Bash Version and Its Problem

The usual starting point is a four-line loop:

```bash title="Bash health poller" linenums="1"
while ! curl -sf http://api.internal/health; do
  sleep 5
done
echo "API is up"
```

This works for interactive use. In a deployment pipeline, it has problems:

- No overall deadline: it runs forever if the API never comes back, and without `--max-time` a single hung request can stall it too.
- No visible distinction between "connection refused" (server not started yet) and "HTTP 503" (server started, app not ready). `curl`'s exit status tells them apart (7 versus 22), but the loop throws it away.
- The loop's exit code means "curl finally succeeded", not "the deploy may proceed", which makes it harder to integrate with pipeline logic.
- No useful output about how long it waited.

---

Here's what the Python version does at each step:

<figure markdown>
![The wait_for_health polling loop, with timeout=120 and interval=5. Send GET /health with a 3-second request timeout. HTTP 200: healthy, continue the deploy. HTTP 503, connection refused or a request timeout: print the status and wait 5 seconds, then check whether 120 seconds have elapsed. No: poll again. Yes: did not recover, exit 1.](../images/health_check/poll_loop.svg){ width="900" }
<figcaption>Every outcome except success leads back to the same deadline check.</figcaption>
</figure>

## The Python Version

The Python version keeps the same loop but adds a deadline and a reason for every failed attempt:

```python title="health_check.py" linenums="1"
import sys
import time

import requests


def wait_for_health(url, timeout=120, interval=5):
    """Poll url until it returns HTTP 200 or timeout expires.

    Returns True if healthy, False if timed out.
    """
    start = time.monotonic()

    while True:
        elapsed = time.monotonic() - start

        if elapsed >= timeout:
            return False

        try:
            resp = requests.get(url, timeout=3)  # (1)!
            if resp.status_code == 200:
                print(f"✓ {url} is healthy ({elapsed:.0f}s)")
                return True
            print(f"  HTTP {resp.status_code} ({elapsed:.0f}s / {timeout}s)")

        except requests.exceptions.ConnectTimeout:  # (2)!
            print(f"  No connection within 3s ({elapsed:.0f}s / {timeout}s)")

        except requests.exceptions.ConnectionError:  # (3)!
            print(f"  Connection refused ({elapsed:.0f}s / {timeout}s)")

        except requests.exceptions.ReadTimeout:  # (4)!
            print(f"  Connected, no response within 3s ({elapsed:.0f}s / {timeout}s)")

        time.sleep(interval)


if __name__ == "__main__":
    url = "http://api.internal/health"

    if not wait_for_health(url, timeout=120, interval=5):
        print(f"✗ {url} did not recover within 120s")
        sys.exit(1)  # (5)!
```

1. `timeout=3` is the per-request timeout: how long to wait to connect, and then for a response. It's separate from the outer `timeout=120` deadline. Elapsed time comes from `time.monotonic()`, a clock that can't jump when the system clock is corrected.
2. No connection within 3 seconds: the host is down, or a firewall is silently dropping packets. `ConnectTimeout` is a subclass of `ConnectionError` too, so it has to be caught **first**; Python runs the first `except` that matches.
3. Any other `ConnectionError`. While a service restarts, that's a refused connection: nothing is listening yet. (A misspelled hostname lands here too, as a name-resolution failure, so a check that never stops refusing is worth a second look at the URL.)
4. The server accepted the connection but didn't answer in time: usually an app that's starting but not ready.
5. `sys.exit(1)` signals failure to whatever called this script: your continuous integration and delivery (CI/CD) pipeline, a Makefile, a parent script.

---

## Running It

Run against a service that's restarting, the script narrates the restart:

```bash title="Running the health check" linenums="1"
python health_check.py
#   Connection refused (0s / 120s)
#   Connection refused (5s / 120s)
#   HTTP 503 (10s / 120s)
#   HTTP 503 (15s / 120s)
# ✓ http://api.internal/health is healthy (20s)
```

![Running the health check script against a starting server, showing connection refused, then 503s, then healthy](../images/terminal/health_check.gif)

The output tells you what the server was doing during the wait. In a CI log, that's useful information. "It spent 10 seconds failing to connect, then 10 seconds returning 503s before coming healthy" is a different story than "it came up immediately."

---

## Checking a JSON Field, Not Just Status Code

A `/health` endpoint can return 200 with a JSON (JavaScript Object Notation) body that reports partial readiness:

```json title="A 200 that isn't healthy" linenums="1"
{"status": "degraded", "database": false, "cache": true}
```

A status-code-only check would pass this. Look at the body itself:

```python title="Checking the response body" linenums="1"
resp = requests.get(url, timeout=3)
if resp.status_code == 200:
    try:
        data = resp.json()
    except ValueError:  # (1)!
        print(f"  HTTP 200, but the body isn't JSON ({elapsed:.0f}s / {timeout}s)")
    else:
        if data.get("status") == "healthy":
            print(f"✓ {url} is healthy ({elapsed:.0f}s)")
            return True
        print(f"  Status: {data.get('status')} ({elapsed:.0f}s / {timeout}s)")
```

1. A proxy's HTML error page or a half-started app can answer 200 with a body that isn't JSON. `resp.json()` then raises an error that is a `ValueError`; catching it keeps the poller polling instead of crashing.

This snippet replaces the `if resp.status_code == 200:` block inside the `wait_for_health()` loop, so a degraded or unparseable answer is just one more failed attempt.

This is where Python clearly beats a `curl` loop: parsing JSON inline without calling `jq` or juggling subshells.

---

## Making It Reusable Across a Deploy Script

A health check that lives in a function can be called from a larger deployment script:

```python title="Integrated into a deploy script" linenums="1"
from health_check import wait_for_health
import sys

def deploy():
    print("→ Applying manifests")
    # ... kubectl apply ...

    print("→ Waiting for rollout")
    # ... kubectl rollout status ...

    print("→ Verifying health")
    if not wait_for_health("http://api.internal/health", timeout=120):
        print("✗ Deploy failed: API did not become healthy")
        sys.exit(1)

    print("✓ Deploy complete")

deploy()
```

Bash functions exist, but sharing logic across files and integrating cleanly with exit codes gets awkward fast. Once a health check has to live inside a deploy pipeline rather than a terminal, the `curl` loop has been outgrown. (The `if __name__ == "__main__":` guard in `health_check.py` is what makes the import safe: the polling only runs when the file is executed directly.)

---

## Practice Exercises

??? question "Exercise 1: Add exponential backoff"
    The current poller waits exactly 5 seconds between each attempt. Modify it so the interval doubles after each failed attempt, up to a maximum of 30 seconds. (This reduces load on a recovering service while still catching a fast recovery.)

    ??? tip "Solution"

        ```python title="Exponential backoff" linenums="1"
        interval = 5
        max_interval = 30

        while True:
            # ... attempt ...
            time.sleep(interval)
            interval = min(interval * 2, max_interval)
        ```

        When many clients poll the same service, add jitter (`time.sleep(interval * random.uniform(0.5, 1))`) so they don't retry in lockstep.

??? question "Exercise 2: Accept the URL as a command-line argument"
    Hardcoding the URL makes the script less reusable. Modify `health_check.py` so the URL is passed as the first argument: `python health_check.py http://api.internal/health`

    ??? tip "Solution"

        ```python title="URL from command line" linenums="1"
        import sys

        if len(sys.argv) < 2:
            print(f"Usage: {sys.argv[0]} <url>")
            sys.exit(2)

        url = sys.argv[1]
        ```

        Exit code 2 is the convention for "called wrong", so a pipeline can tell a usage error from a failed check. Once the script needs flags (`--timeout`, `--interval`), use the [`click`](https://click.palletsprojects.com/) library rather than parsing `sys.argv` by hand.

---

## Quick Recap

| Concept | What It Does |
|:--------|:-------------|
| `requests.get(url, timeout=3)` | HTTP GET with per-request timeout |
| `ConnectTimeout` | No connection in time (host down or packets dropped); catch it before `ConnectionError` |
| `ConnectionError` | Connection refused (process not listening yet) or name not resolvable |
| `ReadTimeout` | Server accepted the connection but didn't respond |
| `resp.status_code` | HTTP status (200, 503, etc.) |
| `resp.json()` | Parse response body as JSON; raises `ValueError` if it isn't |
| `time.monotonic()` | Elapsed-time clock that system clock changes can't move |
| `sys.exit(1)` | Signal failure to calling process |

---

## What's Next

- **[What Just Broke?](parsing_logs.md)** — When the API came back but something still isn't right and you need to read the logs

## Further Reading

### Official Documentation

- [`requests` library](https://requests.readthedocs.io/) — The HTTP library used here
- [`time` module](https://docs.python.org/3/library/time.html) — `time.sleep()`, `time.monotonic()`
- [`sys.exit()`](https://docs.python.org/3/library/sys.html#sys.exit) — Exit codes and pipeline integration

### Exploring Computer Science

- [What an API Actually Is](https://cs.bradpenney.io/essentials/what_is_an_api/) — The contract behind every `requests.get()` here: it's a *library* API call that makes a *web* API call, and why that trips people up

### Exploring Kubernetes

- [kubectl Commands](https://k8s.bradpenney.io/day_one/kubectl/commands/) — When health checking is part of a larger deploy: `kubectl rollout status` and related commands

### Exploring Linux

- [Bash Conditionals](https://linux.bradpenney.io/essentials/bash_conditionals/) — The `if [[ ]]` test patterns that cover simple health checks before Python is needed
