---
date: "2026-05-11 21:23"
title: "Reading and Modifying YAML in Python"
description: "Read, modify, and generate Kubernetes manifests in Python with PyYAML and ruamel.yaml: safe loading, multi-document files, comments, and the Norway problem."
---

# Working with YAML

<!-- PATHWAY_ROADMAP:START -->
<div class="pathway-pills" markdown>
:material-map-marker-path: <span class="pathway-pills__label">Part of a pathway:</span> [Debugging With Nothing But a Terminal](https://bradpenney.io/pathways/nothing-but-a-terminal){: .pathway-pill }
</div>

??? abstract ":material-map-legend: Consult the map"

    <div class="grid cards" markdown>

    -   :material-console: __Debugging With Nothing But a Terminal__ — step 10 of 20

        ---

        ← [`jq`: Parsing JSON](https://tools.bradpenney.io/essentials/jq_parsing_json/) · **you are here** · [`yq`: Wrangling YAML](https://tools.bradpenney.io/essentials/yq_wrangling_yaml/) →

        [Start the pathway →](https://bradpenney.io/pathways/nothing-but-a-terminal)

    </div>
<!-- PATHWAY_ROADMAP:END -->

Platform work runs on YAML (YAML Ain't Markup Language): Kubernetes manifests, Kustomize overlays, Ansible playbooks, Compose files. Editing them by hand is fine for one-offs. For bulk changes, generating manifests from data, or comparing configs across environments, Python does it reliably.

This page goes from reading a manifest to writing it back, then deals with what bites in practice: lost comments, multi-document files, generated manifests, missing keys, and values that YAML quietly turns into booleans.

---

## Where You Might Have Seen This

Every `kubectl apply -f` runs against YAML. Editing replica counts, image tags, or resource limits across 15 Deployments by hand is error-prone and slow. Python can do it in a loop.

If you've used the [config comparison script](../day_one/comparing_configs.md) from Day One, you already know that `json.load()` turns JSON into Python dicts. YAML works the same way: `yaml.safe_load()` turns a YAML file into Python dicts and lists you can read, modify, and write back.

---

## Setup

Python's standard library has no YAML parser. PyYAML is a third-party package; install it into your project's [virtual environment](../day_one/setup.md):

```bash title="Install PyYAML" linenums="1"
pip install pyyaml
```

---

## Reading a YAML File

Reading is one call; the rest is ordinary dictionary access:

```python title="Reading a YAML file" linenums="1"
import yaml

with open("deployment.yaml", encoding="utf-8") as f:
    manifest = yaml.safe_load(f)  # (1)!

print(manifest["metadata"]["name"])         # "myapp"
print(manifest["spec"]["replicas"])         # 3
print(manifest["spec"]["template"]["spec"]  # image string
      ["containers"][0]["image"])
```

1. Always `safe_load`, never `yaml.load()` with an unsafe loader. The unsafe loaders can construct arbitrary Python objects, which lets a crafted file run code. `safe_load` only builds basic types (dicts, lists, strings, numbers, booleans, `None`). This is not optional.

The result is a Python dict. Every YAML key becomes a dict key, every YAML list becomes a Python list, every YAML value becomes the appropriate Python type.

---

## Modifying and Writing Back

Changing a value is an assignment, and writing back is one more call:

```python title="Update image tag and write back" linenums="1"
import sys

import yaml

image_tag = sys.argv[1]  # e.g., "myapp:v1.4.2"

with open("deployment.yaml", encoding="utf-8") as f:
    manifest = yaml.safe_load(f)

# Navigate to the field and update it
manifest["spec"]["template"]["spec"]["containers"][0]["image"] = image_tag  # (1)!

with open("deployment.yaml", "w", encoding="utf-8") as f:
    yaml.dump(manifest, f, sort_keys=False)  # (2)!

print(f"✓ Updated image to {image_tag}")
```

1. This is standard Python dict access: you're just navigating a nested structure. If the path doesn't exist, you get a `KeyError`. Add `.get()` calls at each level if you're not sure the structure is consistent.
2. `sort_keys=False` keeps the keys in the order they were read; by default, `yaml.dump()` sorts every mapping alphabetically, which reorders a manifest. Block style (the readable multi-line format) is already the default in current PyYAML.

```bash title="Using the script" linenums="1"
python update_image.py myapp:v1.4.2
```

![Reading a Deployment manifest prints its name, myapp, its replica count, 3, and its image, myapp:v1.4.1; then update_image.py myapp:v1.4.2 rewrites the image and prints a confirmation.](../images/terminal/pyyaml_read_update.gif)

---

## The Round-Trip Problem

PyYAML does not preserve comments. If your YAML file has comments like `# Adjust this for traffic spikes`, they're gone after a `safe_load` → `dump` cycle:

```yaml title="Before (with comments)" linenums="1"
spec:
  replicas: 3  # Adjust this for traffic spikes
  template:
    metadata:
      labels:
        app: myapp
```

```yaml title="After yaml.dump()" linenums="1"
spec:
  replicas: 3
  template:
    metadata:
      labels:
        app: myapp
```

The comment is lost, and without `sort_keys=False` the key order changes too.

**For scripts that modify files humans also edit**, this is a problem. The choice between the two libraries below comes down to one question:

<figure markdown>
![Choosing a YAML library. Do humans edit this file too? Yes: ruamel.yaml, which round-trips the file with comments and order preserved. No: PyYAML, which is simpler but loses comments when it writes.](../images/yaml/choose_library.svg){ width="900" }
<figcaption>Pick by who else touches the file.</figcaption>
</figure>

=== "ruamel.yaml (preserves comments)"

    ```bash title="Install ruamel.yaml" linenums="1"
    pip install ruamel.yaml
    ```

    ```python title="Round-trip YAML with ruamel.yaml" linenums="1"
    from ruamel.yaml import YAML

    yaml = YAML()  # (1)!
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)  # (2)!

    with open("deployment.yaml", encoding="utf-8") as f:
        manifest = yaml.load(f)

    manifest["spec"]["replicas"] = 5  # comment preserved

    with open("deployment.yaml", "w", encoding="utf-8") as f:
        yaml.dump(manifest, f)
    ```

    1. `YAML()` defaults to round-trip mode, which is also safe: it builds plain data, never arbitrary objects.
    2. Matches the common Kubernetes style, where list items are indented under their key. With it, the file comes back byte-for-byte identical except for the line you changed.

    `ruamel.yaml` was built specifically for this use case. Use it when comment preservation matters.

=== "PyYAML (simple, loses comments)"

    ```python title="Standard PyYAML" linenums="1"
    import yaml

    with open("deployment.yaml", encoding="utf-8") as f:
        manifest = yaml.safe_load(f)

    manifest["spec"]["replicas"] = 5

    with open("deployment.yaml", "w", encoding="utf-8") as f:
        yaml.dump(manifest, f, sort_keys=False)
    ```

    Use PyYAML when the YAML is generated by your pipeline (not hand-edited), or when you're generating new files from scratch.

---

## Multi-Document YAML

Kubernetes manifests often contain multiple resources in one file, separated by `---`:

```yaml title="multi-resource.yaml" linenums="1"
apiVersion: apps/v1
kind: Deployment
metadata:
  name: myapp
---
apiVersion: v1
kind: Service
metadata:
  name: myapp-service
```

`safe_load()` only reads the first document. Use `safe_load_all()` for multi-document files:

```python title="Reading multi-document YAML" linenums="1"
import yaml

with open("multi-resource.yaml", encoding="utf-8") as f:
    documents = [doc for doc in yaml.safe_load_all(f) if doc is not None]  # (1)!

for doc in documents:
    print(f"{doc['kind']}: {doc['metadata']['name']}")
# Deployment: myapp
# Service: myapp-service
```

1. `safe_load_all()` returns a generator, and the list materializes it so you can loop over it more than once. The `if doc is not None` matters: an empty document, such as the one after a trailing `---` that many tools emit, comes back as `None`, and `None['kind']` crashes the loop.

Writing multiple documents back:

```python title="Writing multi-document YAML" linenums="1"
with open("multi-resource.yaml", "w", encoding="utf-8") as f:
    yaml.dump_all(documents, f, sort_keys=False)
```

---

## Generating YAML Programmatically

Sometimes the input is data rather than a manifest: a list of teams that each need a ServiceAccount, or settings per environment that each need a ConfigMap. Python can build the manifests directly. (For variations of one manifest across environments, Kustomize overlays are the declarative standard; generation earns its place when the list itself is the input.)

```python title="Generate a Kubernetes ConfigMap" linenums="1"
import yaml

def make_configmap(name, namespace, data):
    return {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {
            "name": name,
            "namespace": namespace,
        },
        "data": data,
    }

environments = {
    "staging": {"LOG_LEVEL": "DEBUG", "API_URL": "https://staging.api.internal"},
    "production": {"LOG_LEVEL": "INFO", "API_URL": "https://api.internal"},
}

manifests = [
    make_configmap("myapp-config", env, data)
    for env, data in environments.items()
]

with open("configmaps.yaml", "w", encoding="utf-8") as f:
    yaml.dump_all(manifests, f, sort_keys=False)

print(f"✓ Generated {len(manifests)} ConfigMaps")
```

No template language, no `{{ }}` syntax, no whitespace bugs: the manifest is a Python dict, and the YAML library handles quoting and indentation. Commit the generated file and review it like any other manifest.

---

## Handling Missing Keys Safely

Kubernetes manifests have optional fields. Navigating a path that might not exist raises `KeyError`:

```python title="Safe navigation of nested YAML" linenums="1"
# ❌ KeyError if resources or limits isn't set
limit = manifest["spec"]["template"]["spec"]["containers"][0]["resources"]["limits"]["memory"]

# ✅ Safe navigation with .get()
containers = (manifest
    .get("spec", {})
    .get("template", {})
    .get("spec", {})
    .get("containers", []))

if containers:
    resources = containers[0].get("resources", {})
    limits = resources.get("limits", {})
    memory = limits.get("memory", "not set")
    print(f"Memory limit: {memory}")
```

Chaining `.get("key", {})` at each level returns an empty dict if the key is missing, letting the next `.get()` work without raising. Verbose but reliable.

### When YAML Changes Your Values: The Norway Problem

One more trap is specific to PyYAML, which follows the older YAML 1.1 rules. Under those rules, unquoted `yes`, `no`, `on`, and `off` are booleans, so a country code turns into `False`:

```python title="PyYAML reads NO as a boolean" linenums="1"
import yaml

print(yaml.safe_load("country: NO"))    # {'country': False}
print(yaml.safe_load("country: 'NO'"))  # {'country': 'NO'}
```

In a Kubernetes manifest, `value: NO` under `env` loads as `False`, and writing that back produces a manifest the API server rejects, because environment values must be strings. Quote any value that's meant to be a string and could look like a boolean or a number (`"NO"`, `"on"`, `"1.10"`, `"0755"`). `ruamel.yaml` follows YAML 1.2, where only `true` and `false` are booleans, so it reads `NO` as the string it is.

---

## Practice Exercises

??? question "Exercise 1: Update replica count across environments"
    You have `staging.yaml` and `production.yaml`, both Kubernetes Deployment manifests. Write a script that reads both, prints the current replica count for each, and updates staging to 2 replicas and production to 5 replicas.

    ??? tip "Solution"

        ```python title="Update replicas" linenums="1"
        import yaml

        configs = {
            "staging": ("staging.yaml", 2),
            "production": ("production.yaml", 5),
        }

        for env, (path, replicas) in configs.items():
            with open(path, encoding="utf-8") as f:
                manifest = yaml.safe_load(f)

            current = manifest["spec"]["replicas"]
            print(f"{env}: {current} → {replicas} replicas")

            manifest["spec"]["replicas"] = replicas

            with open(path, "w", encoding="utf-8") as f:
                yaml.dump(manifest, f, sort_keys=False)
        ```

        If these manifests are hand-edited, use `ruamel.yaml` instead so their comments survive; and if an autoscaler manages the Deployments, remove `replicas` from the manifests rather than setting it.

??? question "Exercise 2: Extract all image names from a multi-document manifest"
    Given a multi-document YAML file containing several Deployments, print the name and image of every container across all Deployments.

    ??? tip "Solution"

        ```python title="Extract all images" linenums="1"
        import yaml

        with open("manifests.yaml", encoding="utf-8") as f:
            documents = list(yaml.safe_load_all(f))

        for doc in documents:
            if not doc or doc.get("kind") != "Deployment":  # (1)!
                continue
            name = doc["metadata"]["name"]
            containers = (doc.get("spec", {})
                            .get("template", {})
                            .get("spec", {})
                            .get("containers", []))
            for container in containers:
                print(f"{name}/{container['name']}: {container['image']}")
        ```

        1. `not doc` skips the empty documents (`None`) that a stray `---` produces, before `.get()` is called on them.

---

## Quick Recap

| Concept | What It Does |
|:--------|:-------------|
| `yaml.safe_load(f)` | Parse YAML file → Python dict/list (always safe_load) |
| `yaml.dump(data, f, sort_keys=False)` | Write dict/list → YAML, keeping key order |
| `yaml.safe_load_all(f)` | Parse multi-document YAML → generator of dicts (`None` for empty documents) |
| `yaml.dump_all(docs, f)` | Write multiple dicts → multi-document YAML |
| `ruamel.yaml` | Round-trip YAML that preserves comments |
| `.get("key", {})` chained | Navigate nested YAML without KeyError |
| Quote boolean-looking strings | PyYAML (YAML 1.1) reads unquoted `NO`, `on`, `yes` as booleans |

---

## What's Next

- **[`yq`: Wrangling YAML Configs](https://tools.bradpenney.io/essentials/yq_wrangling_yaml/)** on the Dev Tools site — the command-line equivalent of everything above: reading, editing, and merging YAML without writing a Python script.
- **[Is This Whole Stack Healthy?](../efficiency/stack_health.md)** — the next step up on this site: checking many services at once, in parallel.

## Further Reading

### Official Documentation

- [PyYAML documentation](https://pyyaml.org/wiki/PyYAMLDocumentation) — `safe_load`, `dump`, `safe_load_all`
- [`yaml.safe_load` vs `yaml.load`](https://github.com/yaml/pyyaml/wiki/PyYAML-yaml.load(input)-Deprecation) — Why `safe_load` is mandatory

### Libraries

- [`ruamel.yaml`](https://pypi.org/project/ruamel.yaml/) — Comment-preserving YAML for files humans also edit
- [`PyYAML`](https://pypi.org/project/PyYAML/) — the most widely used YAML library for Python

### Deep Dives

- [YAML specification](https://yaml.org/spec/1.2.2/) — YAML 1.2, which `ruamel.yaml` follows; it dropped the 1.1 rules behind the Norway problem

### Exploring Kubernetes

- [kubectl First Deploy](https://k8s.bradpenney.io/day_one/kubectl/first_deploy/) — Applying the manifests you're building and modifying here with `kubectl apply -f`

### Exploring Computer Science

- [How Parsers Work](https://cs.bradpenney.io/efficiency/how_parsers_work/) — What `yaml.safe_load()` is actually doing under the hood when it converts text into Python data structures
