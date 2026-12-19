---
date: "2026-05-11 21:23"
title: "Did the Config Change? Comparing Configs with Python"
description: "Compare JSON and YAML configs as data, not text: catch drift after a deploy, check a live service against what you expect, and report exactly what changed."
---

# Did the Config Change?

<!-- PATHWAY_ROADMAP:START -->
<div class="pathway-pills" markdown>
:material-map-marker-path: <span class="pathway-pills__label">Part of a deep dive:</span> [Day One Task Scripts](health_check.md){: .pathway-pill }
</div>

??? abstract ":material-map-legend: Consult the map"

    <div class="grid cards" markdown>

    -   :material-language-python: __Day One Task Scripts__ — step 3 of 5

        ---

        ← [What Just Broke?](parsing_logs.md) · **you are here** · [Run This Everywhere](run_everywhere.md) →

        [Start the deep dive →](health_check.md)

    </div>
<!-- PATHWAY_ROADMAP:END -->

After a deploy, a service can be slightly off: not broken enough to trigger alerts, but behaving differently. The first question is whether the running configuration is actually what was deployed.

`diff` works on text files. But the config that matters might be a JSON (JavaScript Object Notation) response from an application programming interface (API), the output of `kubectl get configmap -o json`, or a YAML (YAML Ain't Markup Language) file that's gone through several hands. Python compares the data itself, not its text representation. This page builds that comparison for JSON, reuses it for YAML and for a live API, then teaches it to ignore fields that are supposed to change.

---

## The `diff` Approach and Its Limits

The text tool comes first, and it's the right tool for text:

```bash title="Comparing config files with diff" linenums="1"
diff expected.json actual.json
```

`diff` shows line-by-line text differences. A key reordered in a JSON object looks like a change even when the values are identical, and a YAML file with different indentation looks different even if it means the same thing. On the two files below, which hold two real differences, `diff` prints 16 lines. You end up chasing formatting noise instead of real drift.

Python parses the config into data, then compares the data.

---

## The Concept: Structural Comparison

Python's comparison logic ignores formatting and key order, focusing only on the data structure and values.

<figure markdown>
![Comparing expected.json and actual.json as trees, key by key. database.connection.host is "db-01" in both and matches. database.connection.timeout is 30 in expected and 5 in actual: CHANGED. feature_flags.new_checkout is true in expected and absent in actual: MISSING. Nested dicts recurse with a dotted path; formatting and key order never count. The three reports are MISSING, expected only; UNEXPECTED, actual only; and CHANGED, values differ.](../images/comparing_configs/structural_diff.svg){ width="900" }
<figcaption>Two files can differ on every line and still match, or look alike and hide a missing key.</figcaption>
</figure>

---

## Comparing Two JSON Files

Here are the two files the rest of the page works with. They list their keys in a different order and format them differently, and they disagree in exactly two places:

=== "expected.json"

    ```json title="expected.json" linenums="1"
    {
      "database": {
        "connection": {
          "host": "db-01",
          "timeout": 30
        }
      },
      "feature_flags": {
        "new_checkout": true
      },
      "log_level": "info"
    }
    ```

=== "actual.json"

    ```json title="actual.json" linenums="1"
    {
      "log_level": "info",
      "feature_flags": {},
      "database": {
        "connection": {"timeout": 5, "host": "db-01"}
      }
    }
    ```

The script parses both files and walks them key by key:

```python title="compare_json.py" linenums="1"
import json
import sys


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)  # (1)!


def find_differences(expected, actual, path=""):
    """Return a list of human-readable differences between two dicts."""
    differences = []
    all_keys = set(expected) | set(actual)  # (2)!

    for key in sorted(all_keys):
        location = f"{path}.{key}" if path else key

        if key not in actual:
            differences.append(f"MISSING:    {location}  (expected: {expected[key]!r})")
        elif key not in expected:
            differences.append(f"UNEXPECTED: {location}  (got: {actual[key]!r})")
        elif isinstance(expected[key], dict) and isinstance(actual[key], dict):
            differences.extend(find_differences(expected[key], actual[key], location))  # (3)!
        elif expected[key] != actual[key]:
            differences.append(  # (4)!
                f"CHANGED:    {location}\n"
                f"              expected: {expected[key]!r}\n"
                f"              got:      {actual[key]!r}"
            )

    return differences


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} expected.json actual.json")
        sys.exit(2)

    expected = load_json(sys.argv[1])
    actual = load_json(sys.argv[2])

    diffs = find_differences(expected, actual)

    if diffs:
        print(f"✗ {len(diffs)} differences found:\n")
        for d in diffs:
            print(f"  {d}")
        sys.exit(1)
    print("✓ Configurations match")
```

1. `json.load(f)` parses the JSON file into Python data: dicts, lists, strings, numbers. Key order and formatting disappear; only the data remains.
2. `set(expected) | set(actual)` is the union of keys from both dicts, which catches keys in expected but not actual (missing) and keys in actual but not expected (unexpected).
3. When both values are dicts, recurse into them. The `path` argument builds a dotted key path like `"database.connection.timeout"` so you know exactly where the difference is.
4. Each difference is **one** list entry, even when it prints on three lines, so `len(diffs)` counts differences rather than output lines. Lists are compared whole: one changed element reports the entire list as changed.

Usage errors exit with code 2, which keeps code 1 meaning exactly one thing: the configurations differ.

```bash title="Example output" linenums="1"
python compare_json.py expected.json actual.json
# ✗ 2 differences found:
#
#   CHANGED:    database.connection.timeout
#                 expected: 30
#                 got:      5
#   MISSING:    feature_flags.new_checkout  (expected: True)
```

The second one, a feature flag gone missing, is exactly the kind of thing `diff` buries in formatting noise. (`True` is how Python prints JSON's `true`.)

---

## Comparing YAML Files

The same approach works for YAML. Python has no built-in YAML parser, so install the `pyyaml` package into your [virtual environment](setup.md):

```bash title="Install pyyaml" linenums="1"
pip install pyyaml
```

```python title="compare_yaml.py" linenums="1"
import sys

import yaml

from compare_json import find_differences  # (1)!


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)  # (2)!


if __name__ == "__main__":
    diffs = find_differences(load_yaml(sys.argv[1]), load_yaml(sys.argv[2]))
    for d in diffs:
        print(f"  {d}")
    sys.exit(1 if diffs else 0)
```

1. `compare_json.py`'s `if __name__ == "__main__":` guard makes it importable: the comparison logic is reused, not copied.
2. `yaml.safe_load()`, never `yaml.load()` with an unsafe loader. `safe_load` builds only plain data (dicts, lists, strings, numbers); the unsafe loaders can construct arbitrary Python objects, which lets a crafted file run code. Use `safe_load` for every file, including your own.

Once loaded, YAML becomes Python dicts and lists, so the same `find_differences` function works on both.

---

## Comparing Against a Live API Response

Comparing a running service's config against what you expect, with no file on disk for the live side, is where this becomes a daily-use tool. It needs the `requests` library (`pip install requests`):

```python title="Compare expected file against live API" linenums="1"
import sys

import requests

from compare_json import find_differences, load_json


def fetch_live_config(url):
    resp = requests.get(url, timeout=5)
    resp.raise_for_status()
    return resp.json()


expected = load_json("configs/expected.json")
actual = fetch_live_config("http://myapp.internal/api/config")

diffs = find_differences(expected, actual)
for d in diffs:
    print(f"  {d}")
sys.exit(1 if diffs else 0)
```

This is the workflow that catches config drift in a running system: not just after a deploy, but on a schedule or as part of a smoke test. (A config endpoint can expose secrets; if yours does, keep it on an internal address behind authentication, and leave the secret fields out of the comparison with the ignore list below.)

---

## Ignoring Fields You Don't Care About

Some fields change legitimately and shouldn't be compared: timestamps, instance IDs, build hashes. One set removes them:

```python title="Ignoring dynamic fields" linenums="1"
IGNORE_KEYS = {"last_updated", "instance_id", "build_hash"}

def find_differences(expected, actual, path=""):
    differences = []
    all_keys = (set(expected) | set(actual)) - IGNORE_KEYS  # (1)!

    for key in sorted(all_keys):
        # ... rest unchanged
```

1. Set subtraction removes the ignored keys from comparison. To add another field to ignore, edit the set.

Once you're comparing data instead of text, finding drift stops being a needle-in-a-haystack problem and becomes a script you run on a schedule.

---

## Practice Exercises

??? question "Exercise 1: Compare a Kubernetes ConfigMap"
    A Kubernetes ConfigMap can be exported with `kubectl get configmap myconfig -o json`. Write a script that compares the `data` section of two such exports.

    ??? tip "Solution"

        ```python title="Compare ConfigMap data sections" linenums="1"
        import json
        import sys

        from compare_json import find_differences


        def load_configmap_data(path):
            with open(path, encoding="utf-8") as f:
                cm = json.load(f)
            return cm.get("data", {})  # (1)!



        expected = load_configmap_data(sys.argv[1])
        actual   = load_configmap_data(sys.argv[2])
        diffs = find_differences(expected, actual)
        for d in diffs:
            print(f"  {d}")
        ```

        1. `.get("data", {})` returns the `data` field if it exists, or an empty dict if it doesn't. Safer than `cm["data"]`, which would raise a `KeyError` if the field is missing. Comparing only `data` also skips `metadata`, whose `resourceVersion` and timestamps differ on every export.

??? question "Exercise 2: Exit codes for CI integration"
    The script exits with code 1 if differences are found and 0 if not. Extend it so it also exits 2 if it can't read one of the input files (missing, unreadable, or not valid JSON), distinct from a config mismatch.

    ??? tip "Solution"

        ```python title="Distinct exit codes" linenums="1"
        try:
            expected = load_json(sys.argv[1])
            actual = load_json(sys.argv[2])
        except OSError as e:  # (1)!
            print(f"✗ Can't read file: {e}")
            sys.exit(2)  # distinct from a comparison failure (1)
        except json.JSONDecodeError as e:
            print(f"✗ Invalid JSON: {e}")
            sys.exit(2)
        ```

        1. `OSError` covers `FileNotFoundError` and `PermissionError` alike. A pipeline can now tell "the configs differ" (1) from "the check couldn't run" (2), and alert on them differently.

---

## Quick Recap

| Concept | What It Does |
|:--------|:-------------|
| `json.load(f)` | Parse JSON file into Python dict/list |
| `yaml.safe_load(f)` | Parse YAML file into Python dict/list |
| `set(a) \| set(b)` | Union of keys from both dicts |
| One entry per difference | `len(diffs)` counts differences, not printed lines |
| `set(a) - IGNORE_KEYS` | Remove keys you don't want to compare |
| Recursive function | Walk nested dicts to find deep differences |
| `resp.json()` | Parse HTTP response body as JSON |

---

## What's Next

- **[Run This Everywhere](run_everywhere.md)** — When the config is right but you need to verify the same thing across your whole fleet

## Further Reading

### Official Documentation

- [`json` module](https://docs.python.org/3/library/json.html) — `json.load()`, `json.loads()`, `json.dump()`
- [`pyyaml` documentation](https://pyyaml.org/wiki/PyYAMLDocumentation) — `safe_load()` and why to use it

### Deep Dives

- [`deepdiff` library](https://pypi.org/project/deepdiff/) — A more complete solution for production config comparison tools, with type-aware comparison and configurable ignore rules

### Exploring Kubernetes

- [kubectl Commands](https://k8s.bradpenney.io/day_one/kubectl/commands/) — Extracting live config with `kubectl get configmap -o json` and `kubectl get deployment -o yaml`, which feed directly into the comparison scripts here
- [Understanding kubectl](https://k8s.bradpenney.io/day_one/kubectl/understanding/) — What kubectl is actually doing when it talks to the API server
