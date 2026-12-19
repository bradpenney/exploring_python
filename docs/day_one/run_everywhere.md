---
date: "2026-05-11 21:23"
title: "Run This Everywhere: Automating Fleet Checks in Python"
description: "Run a check on every server in a fleet with Python and SSH: per-server results, timeouts that never hang, a pass/fail report, and parallel runs."
---

# Run This Everywhere

<!-- PATHWAY_ROADMAP:START -->
<div class="pathway-pills" markdown>
:material-map-marker-path: <span class="pathway-pills__label">Part of a deep dive:</span> [Day One Task Scripts](health_check.md){: .pathway-pill }
</div>

??? abstract ":material-map-legend: Consult the map"

    <div class="grid cards" markdown>

    -   :material-language-python: __Day One Task Scripts__ — step 4 of 5

        ---

        ← [Did the Config Change?](comparing_configs.md) · **you are here** · [My Bash Script Is Getting Out of Hand](wrapping_bash.md) →

        [Start the deep dive →](health_check.md)

    </div>
<!-- PATHWAY_ROADMAP:END -->

A deploy isn't done until the service is confirmed healthy on every app server. The same shape of task comes up constantly: check disk space on every node before a storage migration, or verify that a new config file landed on every host.

In `bash`, the loop is easy. The hard part is what happens when one server fails, times out, or is unreachable, and the report has to say which one. This page builds a Secure Shell (SSH) fleet check that can't hang, reads its inventory from a file, collects per-server output, and then runs in parallel.

---

## The Bash Loop and Its Gaps

The `bash` version is three lines:

```bash title="Bash: looping over servers" linenums="1"
for server in $(cat servers.txt); do
  ssh "$server" "systemctl is-active myapp"
done
```

This runs the command on each server. What it doesn't do well:

- Collecting which servers passed and which failed
- Handling SSH timeouts without hanging, or a password prompt that waits forever
- Producing a summary you can act on
- Exiting with a useful code for a pipeline

You end up grepping through interleaved stdout, or writing to temp files, or losing track of which output came from which host.

---

## The Python Version

The Python version wraps each SSH call so that every way it can go wrong becomes a result instead of a hang:

```python title="fleet_check.py" linenums="1"
import subprocess
import sys


def check_server(server, command, ssh_timeout=5, cmd_timeout=10):
    """Run command on server via SSH. Returns (success, output, error)."""
    try:
        result = subprocess.run(
            ["ssh",
             "-o", "BatchMode=yes",  # (1)!
             "-o", f"ConnectTimeout={ssh_timeout}",
             "-o", "StrictHostKeyChecking=accept-new",  # (2)!
             server, *command],
            capture_output=True,
            text=True,
            timeout=cmd_timeout,  # (3)!
        )
    except subprocess.TimeoutExpired:
        return False, "", f"no result within {cmd_timeout}s"

    error = result.stderr.strip()
    if result.returncode != 0 and not error:
        error = f"exit status {result.returncode}"  # (4)!
    return result.returncode == 0, result.stdout.strip(), error


def check_fleet(servers, command):
    passed = []
    failed = []

    for server in servers:
        ok, output, error = check_server(server, command)
        print(f"  {'✓' if ok else '✗'} {server}")
        if ok:
            passed.append(server)
        else:
            failed.append((server, error or output))

    return passed, failed


if __name__ == "__main__":
    servers = [
        "app-01.prod.internal",
        "app-02.prod.internal",
        "app-03.prod.internal",
    ]

    command = ["systemctl", "is-active", "--quiet", "myapp"]

    print("Checking fleet...\n")
    passed, failed = check_fleet(servers, command)

    print(f"\n{'✓' if not failed else '✗'} {len(passed)}/{len(servers)} servers healthy")

    if failed:
        print("\nFailed servers:")
        for server, reason in failed:
            print(f"  {server}: {reason}")
        sys.exit(1)
```

1. `BatchMode=yes` makes SSH fail immediately instead of prompting. Without it, a host that wants a password or a passphrase leaves the script waiting at a prompt nobody will answer. Automation should authenticate with keys loaded in `ssh-agent` (or a dedicated, restricted automation key), never a password.
2. `StrictHostKeyChecking=accept-new` trusts a host's key the first time you connect but **refuses to connect if a known host's key ever changes**: a changed key is the signature of a machine-in-the-middle. Never use `=no`, which silently accepts changed keys too and erases that protection. The strongest option for fleet tooling is a `known_hosts` file distributed by your configuration management; `accept-new` is the acceptable automation baseline.
3. `timeout=cmd_timeout` is the Python-level timeout on the whole `subprocess.run()` call: if SSH connects but the remote command hangs, this catches it. `ConnectTimeout` only covers the connection.
4. `systemctl is-active --quiet` reports through its exit status and prints nothing, so a failure with no error text would otherwise show an empty reason.

```bash title="Running it" linenums="1"
python fleet_check.py
# Checking fleet...
#
#   ✓ app-01.prod.internal
#   ✓ app-02.prod.internal
#   ✗ app-03.prod.internal
#
# ✗ 2/3 servers healthy
#
# Failed servers:
#   app-03.prod.internal: exit status 3
```

Exit status 3 is `systemctl` saying the unit isn't active. An unreachable host would report SSH's own message instead (for example `Permission denied (publickey).`), and a hung one `no result within 10s`.

---

## Reading the Server List From a File

Hardcoding servers in the script is fine for one-off tasks. For anything you run regularly, keep the list in a file:

```text title="servers.txt" linenums="1"
app-01.prod.internal
app-02.prod.internal
app-03.prod.internal
```

```python title="Read server list from file" linenums="1"
with open("servers.txt", encoding="utf-8") as f:
    servers = [
        line.strip()
        for line in f
        if line.strip() and not line.startswith("#")  # (1)!
    ]
```

1. Skip blank lines and lines starting with `#`. This lets you comment out servers temporarily in the inventory file without editing the script.

---

## Collecting Per-Server Output

Sometimes the output from each server matters, not just pass/fail. The same `check_server()` function returns it:

```python title="Collecting disk usage per server" linenums="1"
results = {}

for server in servers:
    ok, output, error = check_server(
        server,
        ["df", "--output=pcent", "/"]  # (1)!
    )
    if ok:
        # output is like "Use%\n 63%"
        lines = output.splitlines()
        percent = lines[-1].strip().rstrip("%")
        results[server] = int(percent)
    else:
        results[server] = None

print("Disk usage (root filesystem):\n")
for server, pct in sorted(results.items(), key=lambda x: x[1] or 0, reverse=True):
    if pct is None:
        print(f"  {server:35s} ERROR")
    elif pct >= 90:
        print(f"  {server:35s} {pct}%  ← CRITICAL")
    elif pct >= 80:
        print(f"  {server:35s} {pct}%  ← Warning")
    else:
        print(f"  {server:35s} {pct}%")
```

1. `df --output=pcent /` prints a header and the percentage used on the root filesystem, nothing else, which keeps the output simple to parse. `--output` is a GNU coreutils option, so it's on every mainstream Linux distribution but not on macOS or BSD.

Bash can produce this output. Python lets you sort it, flag the worst offenders, and format it clearly, without `awk` and `sort` pipelines.

---

## Adding Parallelism for Large Fleets

The sequential version waits for each server before moving to the next. For 15 servers that's fine. For 150, with one unreachable host costing up to 10 seconds each, it's slow. Python's `concurrent.futures` runs checks in parallel without you managing threads yourself:

<figure markdown>
![Checking three servers, app-01, app-02 and app-03, with illustrative timings. Sequentially, each check waits for the one before, and the total is the sum. With a ThreadPoolExecutor of max_workers=10, all three run at once and the fleet finishes when the slowest server does: app-02 passes and is collected first, app-01 passes second, and app-03 fails third. as_completed() hands results back in finishing order, then the summary prints.](../images/run_everywhere/thread_pool.svg){ width="900" }
<figcaption>Overlapping the waiting is the whole win; the timings are illustrative.</figcaption>
</figure>

The block below replaces everything after `command = [...]` in `fleet_check.py`'s main section, and reuses `check_server()` unchanged:

```python title="Parallel fleet check" linenums="1"
from concurrent.futures import ThreadPoolExecutor, as_completed

passed = []
failed = []

with ThreadPoolExecutor(max_workers=10) as executor:  # (1)!
    futures = {
        executor.submit(check_server, server, command): server  # (2)!
        for server in servers
    }

    for future in as_completed(futures):  # (3)!
        server = futures[future]
        ok, output, error = future.result()
        print(f"  {'✓' if ok else '✗'} {server}")
        if ok:
            passed.append(server)
        else:
            failed.append((server, error or output))

print(f"\n{'✓' if not failed else '✗'} {len(passed)}/{len(servers)} servers healthy")
for server, reason in sorted(failed):  # (4)!
    print(f"  {server}: {reason}")
sys.exit(1 if failed else 0)
```

1. `max_workers=10` runs up to 10 SSH connections at once. Set it based on your network and the load you're comfortable putting on your servers and your SSH jump hosts. Don't set it to 500.
2. The dictionary maps each pending result (a *future*) back to its server, so the loop knows which host each answer belongs to.
3. `as_completed()` hands results back in the order they *finish*, so fast servers print immediately instead of waiting behind a slow one.
4. Results arrive in finishing order, so sort the failure list before printing it; the report then reads the same on every run. The pass and fail lists and the exit code are exactly what the sequential version produced.

Against five servers, one of which hangs, the parallel run takes as long as the slowest server (here the 10-second timeout) instead of the sum of all five.

`bash` lets you run the same command on every server. Python lets you know what happened on each.

---

## Practice Exercises

??? question "Exercise 1: Add a dry-run flag"
    Modify the script to accept `--dry-run` as a command-line argument. In dry-run mode, print what it would do on each server without actually connecting.

    ??? tip "Solution"

        ```python title="Dry-run flag" linenums="1"
        import sys

        dry_run = "--dry-run" in sys.argv

        for server in servers:
            if dry_run:
                print(f"  [DRY RUN] Would run {command} on {server}")
            else:
                ok, output, error = check_server(server, command)
                # ...
        ```

        Checking `sys.argv` by hand is fine for one flag. Once there are several (`--dry-run`, `--parallel`, `--inventory`), use the [`click`](https://click.palletsprojects.com/) library.

??? question "Exercise 2: Write results to a file"
    Extend the script to write a timestamped summary to a file after running. Each line should be: `timestamp,server,status`.

    ??? tip "Solution"

        ```python title="Write results to CSV" linenums="1"
        from datetime import datetime, timezone

        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")  # (1)!
        with open("fleet_check_results.csv", "a", encoding="utf-8") as f:
            for server in passed:
                f.write(f"{timestamp},{server},ok\n")
            for server, _ in failed:
                f.write(f"{timestamp},{server},failed\n")
        ```

        1. A timestamp in Coordinated Universal Time (UTC), with its offset written into it (`2026-12-19T14:03:20+00:00`), means the same instant on every server and in every pipeline log.

        The `"a"` mode appends to the file rather than overwriting it, so successive runs build a history.

---

## Quick Recap

| Concept | What It Does |
|:--------|:-------------|
| `subprocess.run([...], capture_output=True)` | Run a command and capture stdout/stderr |
| `-o BatchMode=yes` | SSH fails instead of waiting at a password prompt |
| `timeout=N` in `subprocess.run` | Kill the process if it hangs longer than N seconds |
| `result.returncode` | 0 = success, non-zero = failure |
| List comprehension with `if` | Filter blank lines from inventory file |
| `ThreadPoolExecutor` + `as_completed()` | Run checks in parallel; results arrive in finishing order |

---

## What's Next

- **[My Bash Script Is Getting Out of Hand](wrapping_bash.md)** — When you need to run a more complex sequence of shell commands per server, not just one

## Further Reading

### Official Documentation

- [`subprocess` module](https://docs.python.org/3/library/subprocess.html) — Full subprocess docs
- [`concurrent.futures`](https://docs.python.org/3/library/concurrent.futures.html) — Thread and process pool executors
- [OpenSSH client options](https://man.openbsd.org/ssh_config) — `BatchMode`, `ConnectTimeout`, `StrictHostKeyChecking`, and other SSH options

### Deep Dives

- [`fabric` library](https://www.fabfile.org/) — A higher-level library for SSH automation in Python, worth knowing once fleet operations become a regular part of your work
- [`paramiko`](https://www.paramiko.org/) — Direct SSH from Python without calling the `ssh` binary, useful when you need more control over the connection

### Exploring Linux

- [Processes](https://linux.bradpenney.io/essentials/processes/) — `systemctl`, service states, and what your fleet checks are actually verifying at the OS level
- [Users and Groups](https://linux.bradpenney.io/essentials/users_and_groups/) — SSH access, user permissions, and why your automation might be refused on certain hosts
- [Bash Loops](https://linux.bradpenney.io/essentials/bash_loops/) — The loop-over-hosts pattern that works until you need parallelism or structured error handling
- [Bash Functions](https://linux.bradpenney.io/essentials/bash_functions/) — Structuring fleet scripts with functions: what the bash equivalent of this article looks like
