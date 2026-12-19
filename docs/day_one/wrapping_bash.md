---
date: "2026-05-11 21:23"
title: "When Your Bash Script Gets Out of Hand: Switch to Python"
description: "Move a sprawling bash deploy script to Python with subprocess: the same commands, plus real error handling, timeouts, logging, and readable control flow."
---

# My Bash Script Is Getting Out of Hand

<!-- PATHWAY_ROADMAP:START -->
<div class="pathway-pills" markdown>
:material-map-marker-path: <span class="pathway-pills__label">Part of a deep dive:</span> [Day One Task Scripts](health_check.md){: .pathway-pill }
</div>

??? abstract ":material-map-legend: Consult the map"

    <div class="grid cards" markdown>

    -   :material-language-python: __Day One Task Scripts__ — step 5 of 5

        ---

        ← [Run This Everywhere](run_everywhere.md) · **you are here** · *(last step)* →

        [Start the deep dive →](health_check.md)

    </div>
<!-- PATHWAY_ROADMAP:END -->

Deploy scripts start small: 15 lines, maybe. Then they grow to 80 lines, nested `if` statements, error handling that's a mess of `|| exit 1` chained everywhere, and a teammate asking what it does, followed by a 10-minute explanation. [Functions](https://linux.bradpenney.io/essentials/bash_functions/) help organize it, but only so far.

The commands themselves are fine. It's the logic around them that's the problem.

Python keeps running the exact same commands while adding real control flow, proper error handling, and code that reads like what it does. This page builds one reusable `run()` wrapper, uses it to capture output and handle failures selectively, explains why the list form beats `shell=True`, and ends with a complete deploy script.

---

## The Concept: The `run()` Wrapper

The `run()` wrapper handles the repetitive boilerplate of execution, logging, and error checking so your deployment logic stays clean.

<figure markdown>
![The run() wrapper. It logs the command, then calls subprocess.run. Return code 0: success, log the output and return the result to the caller. Non-zero: if check=True, the default, log the failure and call sys.exit with the command's own return code; if check=False, return the result and let the caller decide.](../images/wrapping_bash/run_wrapper.svg){ width="900" }
<figcaption>Failing loudly is the default; opting out is explicit.</figcaption>
</figure>

---

## The Pattern: A `run()` Wrapper

The core of wrapping shell commands in Python is a single reusable function:

```python title="The run() function" linenums="1"
import shlex
import subprocess
import sys


def run(command, check=True, capture=False, timeout=300):
    """Run a command (a list of arguments, never a shell string).

    Prints the command before running it. Exits on failure or timeout
    unless check=False. Returns the CompletedProcess result.
    """
    print(f"→ {shlex.join(command)}")  # (1)!

    try:
        result = subprocess.run(
            command,
            text=True,
            capture_output=capture,  # (2)!
            timeout=timeout,  # (3)!
        )
    except subprocess.TimeoutExpired:
        print(f"\n✗ Timed out after {timeout}s: {shlex.join(command)}", file=sys.stderr)
        sys.exit(124)

    if result.returncode != 0:
        if check:
            if capture and result.stderr:
                print(result.stderr.rstrip(), file=sys.stderr)
            print(f"\n✗ Command failed (exit {result.returncode}): {shlex.join(command)}",
                  file=sys.stderr)
            sys.exit(result.returncode)  # (4)!

    return result
```

1. `shlex.join()` quotes each argument the way a shell would, so the logged line can be copied and pasted into a terminal exactly.
2. Without `capture`, the command's output streams straight to your terminal as it runs, which is what you want for `kubectl rollout status`. With `capture=True`, it's collected for your code to read, and its error text is printed only if the failure ends the script.
3. Every command gets a deadline. A command that hangs (a stuck API call, a prompt nobody will answer) stops the script with exit code 124, the same code the `timeout` command uses, instead of stalling the pipeline forever.
4. Exiting with `result.returncode` rather than always `sys.exit(1)` preserves the original exit code, which matters if something is calling your script and checking why it failed.

!!! warning "Gotcha: The Shell Environment"

    When you run a command via `subprocess.run()`, Python starts a **new process**. It inherits your environment variables (`PATH`, `USER`, etc.), but it **does not** load your `.bashrc`, `.zshrc`, or shell aliases.

    - **Aliases won't work:** If you have `alias k=kubectl`, `run(["k", "get", "pods"])` will fail. Always use the full command name.
    - **Shell functions won't work:** If you've defined a bash function in your profile, Python won't see it.
    - **PATH matters:** If `kubectl` is in a non-standard location not in your `PATH`, you'll need to use the absolute path or update `os.environ["PATH"]` in your script.

With this function, your deploy script becomes readable:

```python title="deploy.py — using run()" linenums="1"
def deploy(environment, image):
    print(f"\n=== Deploying {image} to {environment} ===\n")

    run(["kubectl", "apply", "-f", f"manifests/{environment}/"])  # (1)!

    run(["kubectl", "rollout", "status",
         "deployment/myapp",
         f"--namespace={environment}",
         "--timeout=120s"])

    result = run(["kubectl", "get", "deployment", "myapp",  # (2)!
                  f"--namespace={environment}",
                  "-o", "jsonpath={.spec.template.spec.containers[0].image}"],
                 capture=True)
    if result.stdout.strip() != image:
        print(f"✗ Running {result.stdout.strip()!r}, expected {image!r}")
        sys.exit(1)

    print(f"\n✓ Deploy complete: {image} → {environment}")


deploy("staging", "myapp:v1.4.2")
```

1. The image reference lives in the manifests directory: update the manifest, commit it, then deploy. `kubectl apply -f` deploys whatever is in `manifests/staging/`. Never use `kubectl set image` to mutate a running deployment directly.
2. The `image` argument is a check, not an instruction: after the rollout, the script reads back the image the Deployment actually runs and fails if it isn't the one you meant to ship. That catches the classic mistake of deploying a manifest you forgot to update.

Every command is logged before it runs. Every failure stops the script and shows you what failed. The logic reads like a deployment runbook.

!!! tip "If your cluster runs GitOps"

    With a GitOps controller such as Flux reconciling the cluster from Git, don't `kubectl apply` at all: the merged commit *is* the deploy, and a hand-applied change is either reverted by the controller or becomes drift. The `run()` wrapper is still the right tool there, for the verification half: wait for the rollout, then check the running image.

---

## Capturing Output When You Need It

Sometimes the script needs the output of a command, not just its success. `capture=True` returns it:

```python title="Capturing command output" linenums="1"
result = run(
    ["kubectl", "get", "deployment", "myapp",
     "-o", "jsonpath={.status.readyReplicas}"],
    capture=True
)

ready_replicas = int(result.stdout.strip() or 0)  # (1)!
print(f"Ready replicas: {ready_replicas}")

if ready_replicas < 3:
    print(f"✗ Expected 3 ready replicas, got {ready_replicas}")
    sys.exit(1)
```

1. When no replicas are ready, Kubernetes omits the `readyReplicas` field, so `kubectl` prints nothing, and `int("")` raises `ValueError`. `or 0` turns the empty string into the zero it means.

In `bash` this is `$(kubectl get ...)` inside an `if`. Fine for one level. Python scales better when you need to parse, compare, or do arithmetic with the result.

---

## Handling Failures Selectively

Not every failed command should stop the script. Sometimes the script tries something, checks whether it worked, and handles each case:

```python title="Conditional failure handling" linenums="1"
# Check if the namespace exists before trying to create it
result = run(
    ["kubectl", "get", "namespace", "myapp-staging"],
    check=False,    # don't exit on failure
    capture=True,
)

if result.returncode != 0:
    print("Namespace doesn't exist; creating it")
    run(["kubectl", "create", "namespace", "myapp-staging"])
else:
    print("Namespace already exists")
```

In `bash` this is `if kubectl get namespace ... 2>/dev/null; then`. Python is cleaner, and with `check=False` the wrapper leaves the expected "not found" error for your code to handle rather than printing it. (In a declarative setup, the namespace belongs in the manifests and `kubectl apply` creates it; the pattern matters for the cases that can't be declared.)

---

## Avoiding `shell=True`

A common shortcut is `subprocess.run("kubectl apply -f manifests/", shell=True)`. Avoid it.

`shell=True` passes the command string to `/bin/sh`, which means shell metacharacters (`$`, `;`, `&&`, and so on) are interpreted. If any part of that string contains a variable you didn't control, you have a command injection risk: a namespace of `staging; rm -rf ~` runs both commands.

```python title="shell=True vs list form" linenums="1"
# ❌ shell=True: vulnerable if namespace comes from user input or env
run_bad = subprocess.run(
    f"kubectl apply -f manifests/ --namespace={namespace}",
    shell=True
)

# ✅ List form: each argument is passed directly, no shell interpretation
run_good = subprocess.run(
    ["kubectl", "apply", "-f", "manifests/", f"--namespace={namespace}"]
)
```

The list form removes shell injection entirely; no character in an argument can start a second command. It doesn't make every value safe, though: an argument that begins with `-` can still be read as an option by the program you're calling (a "file name" of `--all`). Validate inputs before they reach a command (the full script below restricts the environment to a fixed list), and use `--` to end option parsing where the command supports it.

The only time you need `shell=True` is for shell features that can't be restructured, such as a pipeline that's easier as one line. Even then, pass no outside input into the string, and comment why. Usually the pipe is better done in Python: capture the first command's output and process it directly.

---

## A Complete Deployment Script

The pieces combine into one script with a proper command-line interface built on [`click`](https://click.palletsprojects.com/) (`pip install click`):

```python title="deploy.py — full example" linenums="1"
import shlex
import subprocess
import sys

import click


def run(command, check=True, capture=False, timeout=300):
    print(f"→ {shlex.join(command)}")
    try:
        result = subprocess.run(command, text=True, capture_output=capture, timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"\n✗ Timed out after {timeout}s: {shlex.join(command)}", file=sys.stderr)
        sys.exit(124)
    if result.returncode != 0 and check:
        if capture and result.stderr:
            print(result.stderr.rstrip(), file=sys.stderr)
        print(f"\n✗ Failed (exit {result.returncode}): {shlex.join(command)}", file=sys.stderr)
        sys.exit(result.returncode)
    return result


def deploy(env, image, dry_run=False):
    print(f"\n{'[DRY RUN] ' if dry_run else ''}Deploying {image} → {env}\n")

    steps = [
        ["kubectl", "apply", "-f", f"manifests/{env}/"],
        ["kubectl", "rollout", "status", "deployment/myapp",
         f"--namespace={env}", "--timeout=120s"],
    ]

    for step in steps:
        if dry_run:
            print(f"→ [DRY RUN] {shlex.join(step)}")
        else:
            run(step)

    if dry_run:
        return

    result = run(["kubectl", "get", "deployment", "myapp", f"--namespace={env}",
                  "-o", "jsonpath={.spec.template.spec.containers[0].image}"],
                 capture=True)
    if result.stdout.strip() != image:
        print(f"✗ Running {result.stdout.strip()!r}, expected {image!r}", file=sys.stderr)
        sys.exit(1)
    print(f"\n✓ {image} is running in {env}")


@click.command()
@click.argument("environment", type=click.Choice(["staging", "production"]))
@click.argument("image")
@click.option("--dry-run", is_flag=True, help="Print commands without running them")
def main(environment, image, dry_run):
    deploy(environment, image, dry_run=dry_run)


if __name__ == "__main__":
    main()
```

```bash title="Using the deploy script" linenums="1"
# Show what would happen
python deploy.py staging myapp:v1.4.2 --dry-run

# Actually deploy
python deploy.py staging myapp:v1.4.2
```

`click.Choice` rejects anything but `staging` or `production` before a single command runs, so a typo like `prod` exits with a usage error (code 2) instead of applying a directory that doesn't exist.

This is a scaffold for the deploy scripts that follow. Start here and add what your deploy actually needs.

!!! tip "Make It Actionable"

    A script that lives only on one laptop helps nobody:

    1. Keep it in a `scripts/` directory in the project, or in your team's internal tooling repository, next to a `requirements.txt`.
    2. Run it from CI/CD (continuous integration and delivery) rather than by hand, so every deploy leaves a log.
    3. Use `--dry-run` to review the commands before they touch production.

---

## Practice Exercises

??? question "Exercise 1: Add a rollback command"
    Extend the deploy script with a `--rollback` flag. When `--rollback` is passed, run `kubectl rollout undo deployment/myapp` instead of the normal deploy steps.

    ??? tip "Solution"

        ```python title="Rollback flag" linenums="1"
        @click.command()
        @click.argument("environment", type=click.Choice(["staging", "production"]))
        @click.argument("image")
        @click.option("--dry-run", is_flag=True, help="Print commands without running them")
        @click.option("--rollback", is_flag=True, help="Roll back to previous deployment")
        def main(environment, image, dry_run, rollback):
            if rollback:
                run(["kubectl", "rollout", "undo", "deployment/myapp",
                     f"--namespace={environment}"])
            else:
                deploy(environment, image, dry_run=dry_run)
        ```

        `rollout undo` is the emergency brake, not the fix: the manifests in Git still name the new image, so the next deploy reapplies it. Follow every undo with a reverted commit so the repository matches the cluster again. (Under GitOps, the revert *is* the rollback.)

??? question "Exercise 2: Log every command to a file"
    Modify the `run()` function so every command and its output is written to a timestamped log file in addition to printing to the terminal.

    ??? tip "Solution"

        ```python title="Logging to file" linenums="1"
        from datetime import date, datetime, timezone

        LOG_FILE = f"deploy_{date.today()}.log"

        def run(command, check=True, capture=False, timeout=300):
            cmd_str = shlex.join(command)
            print(f"→ {cmd_str}")
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(f"[{datetime.now(timezone.utc).isoformat()}] {cmd_str}\n")

            result = subprocess.run(command, text=True, capture_output=True,
                                    timeout=timeout)

            if result.stdout:
                print(result.stdout.rstrip())
                with open(LOG_FILE, "a", encoding="utf-8") as log:
                    log.write(result.stdout)

            # ... rest of the function
        ```

        Capturing everything means output appears only when each command finishes, rather than streaming. Before logging command output, check that it can't contain secrets: `kubectl get secret -o yaml` would write them straight into the log file.

---

## Quick Recap

| Concept | What It Does |
|:--------|:-------------|
| `subprocess.run([...])` | Run a command; returns a `CompletedProcess` |
| `text=True` | Decode stdout/stderr as strings (not bytes) |
| `capture_output=True` | Capture stdout/stderr instead of printing |
| `result.returncode` | 0 = success, non-zero = failure |
| `timeout=N` | Stop a hung command instead of stalling the pipeline |
| `check=False` | Don't exit on failure; let the caller decide |
| `shell=True` | Avoid; the list form removes shell injection (still validate inputs) |

---

## What's Next

- **[The "Don't Do This" Guide](safety_guide.md)** — Security and safety rules before you run any of this in production

## Further Reading

### Official Documentation

- [`subprocess` module](https://docs.python.org/3/library/subprocess.html) — Complete reference for `subprocess.run`, `Popen`, and related
- [`click`](https://click.palletsprojects.com/) — building proper command-line interfaces
- [`shlex.join`](https://docs.python.org/3/library/shlex.html#shlex.join) — shell-quoting a command list for logs

### Deep Dives

- [subprocess security considerations](https://docs.python.org/3/library/subprocess.html#security-considerations) — The official docs on `shell=True` risks

### Exploring Linux

- [Pipes and Redirection](https://linux.bradpenney.io/essentials/pipes_and_redirection/) — The bash patterns this article replaces: `|`, `>`, `2>&1`, and why Python handles them more cleanly
- [Command Line Fundamentals](https://linux.bradpenney.io/essentials/command_line_fundamentals/) — The foundation this article assumes you already have
- [Bash Functions](https://linux.bradpenney.io/essentials/bash_functions/) — The function and library patterns this article builds on: `local` variables, `source`-based libraries, the `main "$@"` structure
- [Arguments and Exit Codes](https://linux.bradpenney.io/essentials/bash_arguments/) — `$1`, `$@`, and exit code patterns: what the bash side looks like before Python takes over
