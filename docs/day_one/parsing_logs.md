---
date: "2026-05-11 21:23"
title: "What Just Broke? Parsing Application Logs with Python"
description: "Use Python to parse application log files — count errors by component, find when errors started, and understand failure patterns that grep alone can't surface."
---

# What Just Broke?

<!-- PATHWAY_ROADMAP:START -->
<div class="pathway-pills" markdown>
:material-map-marker-path: <span class="pathway-pills__label">Part of a deep dive:</span> [Day One Task Scripts](health_check.md){: .pathway-pill }
</div>

??? abstract ":material-map-legend: Consult the map"

    <div class="grid cards" markdown>

    -   :material-language-python: __Day One Task Scripts__ — step 2 of 5

        ---

        ← [Is It Still Up?](health_check.md) · **you are here** · [Did the Config Change?](comparing_configs.md) →

        [Start the deep dive →](health_check.md)

    </div>
<!-- PATHWAY_ROADMAP:END -->

Quality assurance (QA) reports that the login flow is broken. On the app server, `tail -f` shows a log moving fast, with hundreds of `ERROR` lines and no way to tell signal from noise. `grep ERROR app.log | head -20` gives 20 lines that could be anything.

The job is to understand the failure, not just find it, and that's the gap between `grep` and Python. This page closes it in steps: count the errors, group them by component, find when they started, then combine all three into a script worth keeping.

---

## The Concept: Finding vs. Understanding

`grep` and Python start from the same log file and stop at very different places:

<figure markdown>
![Two ways to read a log file. The grep way, finding: grep ERROR returns hundreds of matching lines and no answer. The Python way, understanding: parse and filter the file, then count errors by component, find the time window and calculate the error rate, and combine them into an actionable summary: which component, since when, how bad.](../images/parsing_logs/finding_vs_understanding.svg){ width="900" }
<figcaption>Finding the lines is step one; the questions start after.</figcaption>
</figure>

---

## What `grep` Does Well (and Where It Stops)

`grep` is the right first move, and it does exactly one thing:

```bash title="grep: finding errors" linenums="1"
grep ERROR /var/log/myapp/app.log
```

`grep` finds every line containing "ERROR". That's useful. But it doesn't answer:

- How many errors are there versus total log volume?
- Which component is producing them?
- When did they start? Did the count spike at a specific time?
- Is it one recurring error or twenty different ones?

To answer those questions in `bash` you're writing `awk`, accumulating into temp files, or running five separate commands. Python does it in one script you can keep and reuse.

---

## Start Simple: Count the Errors

The first question is scale: how many errors, out of how many lines?

```python title="count_errors.py" linenums="1"
import sys

log_file = sys.argv[1] if len(sys.argv) > 1 else "/var/log/myapp/app.log"

total_lines = 0
error_count = 0

with open(log_file, encoding="utf-8", errors="replace") as f:  # (1)!
    for line in f:  # (2)!
        total_lines += 1
        if " ERROR " in line:  # (3)!
            error_count += 1

print(f"{error_count:,} errors in {total_lines:,} total lines")
if total_lines > 0:
    print(f"Error rate: {error_count / total_lines * 100:.1f}%")
```

1. `with open(...)` closes the file when the block exits, with no `f.close()` needed. `encoding="utf-8"` makes the result the same on every machine (the default depends on the system's locale), and `errors="replace"` turns a stray invalid byte into `�` instead of crashing halfway through a log.
2. **Memory efficient:** the loop reads the file one line at a time, so it works the same on a 1 KB file or a 10 GB one.
3. The spaces around `ERROR` match the level field, not a message that happens to contain the word.

!!! tip "Scaling to Giant Logs"

    Many tutorials show `f.readlines()`, which reads the **entire file** into memory at once. On a multi-gigabyte production log, that can push a small server into memory pressure, or get a process killed by the kernel's out-of-memory (OOM) killer, and the process it picks may be your application rather than your script. Use `for line in f:` and memory use stays flat whatever the file size.

```bash title="Running it" linenums="1"
python count_errors.py /var/log/myapp/app.log
# 847 errors in 12,304 total lines
# Error rate: 6.9%
```

![Running count_errors.py against a 12,304-line application log: it prints 847 errors in 12,304 total lines and an error rate of 6.9%.](../images/terminal/count_errors.gif)

That one number already says something: a 6.9% error rate on login is a problem, while 0.01% might be acceptable noise.

---

## Find Which Component Is Failing

Most application logs follow a pattern. A common one:

```text title="app.log" linenums="1"
2024-01-15 14:23:01 ERROR [AuthService] Token validation failed for user 4821
2024-01-15 14:23:01 INFO  [RequestRouter] GET /api/login 401
2024-01-15 14:23:02 ERROR [AuthService] Token validation failed for user 9334
2024-01-15 14:23:02 ERROR [DatabasePool] Connection timeout after 5000ms
```

The component name is in brackets. Pull it out:

```python title="errors_by_component.py" linenums="1"
import sys
from collections import Counter  # (1)!

log_file = sys.argv[1] if len(sys.argv) > 1 else "/var/log/myapp/app.log"

components = Counter()
error_count = 0

with open(log_file, encoding="utf-8", errors="replace") as f:
    for line in f:
        if " ERROR " in line:
            error_count += 1
            try:
                component = line.split("[")[1].split("]")[0]  # (2)!
                components[component] += 1
            except IndexError:
                components["unknown"] += 1

print(f"\n{error_count} errors across {len(components)} components:\n")
for component, count in components.most_common():  # (3)!
    bar = "█" * min(count // 10, 40)
    print(f"  {component:25s} {count:5d}  {bar}")
```

1. `Counter` is a dictionary that counts things. `Counter()` starts empty; `counter[key] += 1` increments the count for that key, starting from zero.
2. `line.split("[")` splits the string on `[`, giving a list. `[1]` takes the second element (after the first `[`). `.split("]")[0]` then takes the part before `]`. Brittle if the format changes, but effective for a consistent log format.
3. `most_common()` returns `(key, count)` pairs sorted by count, highest first, so the worst offender leads.

```text title="Output" linenums="1"
847 errors across 3 components:

  AuthService                 821  ████████████████████████████████████████
  DatabasePool                 24  ██
  RequestRouter                 2
```

Now the picture is clear: it's almost entirely `AuthService`. The database pool errors may be a separate problem or a side effect; either way, the place to start looking is obvious. (The bar is capped at 40 blocks, one per 10 errors.)

---

## Find When the Errors Started

If your log lines start with a fixed-width timestamp, the first 19 characters are the time, and the first and last errors bound the window:

```python title="Find error window" linenums="1"
first_error = None
last_error = None
error_count = 0

with open(log_file, encoding="utf-8", errors="replace") as f:
    for line in f:
        if " ERROR " in line:
            error_count += 1
            if first_error is None:
                first_error = line[:19]
            last_error = line[:19]

if first_error:
    print(f"First error: {first_error}")
    print(f"Last error:  {last_error}")
    print(f"Error window: {error_count} errors between those timestamps")
```

Cross that timestamp against your deploy log and you know immediately whether the errors started with the deploy. (Log timestamps without a time zone are usually the server's local time; check before comparing against a pipeline that logs in UTC.)

---

## Putting It Together

The three questions fit in one script, with a usage message when the log file is missing:

```python title="log_summary.py — full script" linenums="1"
import sys
from collections import Counter


def summarize_log(log_file):
    total_lines = 0
    error_count = 0
    first_error = None
    last_error = None
    components = Counter()

    with open(log_file, encoding="utf-8", errors="replace") as f:
        for line in f:
            total_lines += 1
            if " ERROR " in line:
                error_count += 1
                if first_error is None:
                    first_error = line[:19]
                last_error = line[:19]

                try:
                    component = line.split("[")[1].split("]")[0]
                    components[component] += 1
                except IndexError:
                    components["unknown"] += 1

    if error_count == 0:
        print(f"✓ No errors found in {total_lines} log lines")
        return

    rate = error_count / total_lines * 100
    print(f"✗ {error_count} errors in {total_lines} lines ({rate:.1f}%)")
    print(f"  First: {first_error}")
    print(f"  Last:  {last_error}")
    print("\nErrors by component:")
    for component, count in components.most_common():
        print(f"  {component:25s} {count}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <log_file>")
        sys.exit(1)
    summarize_log(sys.argv[1])
```

This is a script you keep. Add it to your dotfiles or internal tooling repo. Run it on any structured log file.

---

!!! tip "Different log format?"

    Not every log uses `[ComponentName]`. If yours uses `key=value` pairs instead:

    ```python title="Parsing key=value logs" linenums="1"
    # Format: "2024-01-15T14:23:01Z level=ERROR component=AuthService message=..."
    parts = dict(p.split("=", 1) for p in line.split() if "=" in p)
    component = parts.get("component", "unknown")
    ```

    The extraction changes; the rest of the script stays the same. (Splitting on spaces breaks quoted values such as `message="token expired"`; for those, `shlex.split(line)` respects the quotes.) If the logs are JSON, one object per line, skip the parsing entirely: `json.loads(line)` returns a dictionary.

---

## Practice Exercises

??? question "Exercise 1: Find the most common error message"
    Instead of grouping by component, group by the error message text. Use the same `Counter` approach, but extract the part of the line after the component name.

    ??? tip "Solution"

        ```python title="Group by message" linenums="1"
        messages = Counter()

        with open(log_file, encoding="utf-8", errors="replace") as f:
            for line in f:
                if " ERROR " not in line:
                    continue
                try:
                    # "... ERROR [Component] The actual message here"
                    after_bracket = line.split("]", 1)[1].strip()
                    messages[after_bracket] += 1
                except IndexError:
                    messages[line.strip()] += 1

        print("\nTop error messages:")
        for msg, count in messages.most_common(5):
            print(f"  {count:4d}  {msg[:80]}")
        ```

        Run it on the sample log and the token errors barely show up: `Token validation failed for user 4821` and `... user 9334` count as different messages, so 821 errors scatter across hundreds of keys. Normalize the variable parts before counting, for example `re.sub(r"\d+", "N", after_bracket)`, and they collapse into one line with a count of 821.

??? question "Exercise 2: Filter by time range"
    Modify the script to only count errors that occurred after a specific timestamp. For example: only errors after `2024-01-15 14:10:00`.

    ??? tip "Solution"

        ```python title="Time-filtered errors" linenums="1"
        cutoff = "2024-01-15 14:10:00"
        recent_errors = 0

        with open(log_file, encoding="utf-8", errors="replace") as f:
            for line in f:
                if " ERROR " in line and line[:19] >= cutoff:  # (1)!
                    recent_errors += 1

        print(f"{recent_errors} errors since {cutoff}")
        ```

        1. Timestamps in this `YYYY-MM-DD HH:MM:SS` (ISO 8601) shape sort the same way as strings and as times, so a plain string comparison works, as long as every line uses the same format and time zone.

---

## Quick Recap

| Concept | What It Does |
|:--------|:-------------|
| `open(file, encoding="utf-8")` + `for line in f:` | Read file one line at a time (memory efficient, same result on every machine) |
| `line[:19]` | Extract fixed-width timestamp from start of line |
| `Counter` | Count occurrences of any key |
| `most_common()` | Return items sorted by count, highest first |
| `line.split("[")[1].split("]")[0]` | Extract text between brackets |

---

## What's Next

- **[Did the Config Change?](comparing_configs.md)** — When you suspect the error is configuration drift, not application code

## Further Reading

### Official Documentation

- [`collections.Counter`](https://docs.python.org/3/library/collections.html#collections.Counter) — The counting dictionary
- [Python file I/O](https://docs.python.org/3/tutorial/inputoutput.html#reading-and-writing-files) — `open()`, `readlines()`, `with` statement

### Deep Dives

- [Regular expressions in Python](https://docs.python.org/3/library/re.html) — for log formats that aren't cleanly delimited by brackets or spaces.

### Exploring Linux

- [Reading Logs](https://linux.bradpenney.io/day_one/reading_logs/) — The Linux side: `journalctl`, `tail -f`, and navigating log files from the command line
- [grep](https://linux.bradpenney.io/essentials/grep/) — When your log parsing can stay in bash, `grep` is what you reach for first
- [Bash Loops](https://linux.bradpenney.io/essentials/bash_loops/) — The `while IFS= read -r` pattern that handles simple log cases before Python is worth it
