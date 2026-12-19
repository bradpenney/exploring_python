---
date: "2026-07-28 14:00"
title: "Is This Whole Stack Healthy? Checking Services in Parallel"
description: "Check dozens of services at once with ThreadPoolExecutor, why Python's GIL blocks a CPU-bound speedup, and when to reach for multiprocessing instead."
---

# Is This Whole Stack Healthy?

!!! tip "Part of Efficiency"
    This is part of [Efficiency](overview.md): professional Python patterns for working platform engineers.

[Is It Still Up?](../day_one/health_check.md) covered polling one service until it comes back healthy. A real deploy rarely touches one service: it's a stack of them, and "is this whole stack healthy" means running that same check against 40 URLs, not one.

Loop over the list and check each one in turn, and the total wait is the *sum* of every service's response time. With the 3-second request timeout below, a bad deploy that leaves forty services hanging costs two full minutes before the script can say so, and even a healthy stack pays every response time back to back. Almost all of that time is each request sitting on the network waiting for a reply, not doing anything that needs your CPU.

This page fixes that with threads, explains why threads work here despite Python's Global Interpreter Lock (GIL), then measures where they stop working, and what separate processes buy instead.

---

## The Sequential Version and Its Problem

The starting point checks each service, one after another:

```python title="Sequential health check across a stack" linenums="1"
import requests

SERVICES = [
    "http://auth.internal/health",
    "http://billing.internal/health",
    "http://orders.internal/health",
    "http://inventory.internal/health",
    "http://notifications.internal/health",
    # ... 35 more
]


def check_one(url):
    try:
        resp = requests.get(url, timeout=3)
        return url, resp.status_code == 200
    except requests.exceptions.RequestException:
        return url, False


results = {}
for url in SERVICES:  # (1)!
    name, healthy = check_one(url)
    results[name] = healthy

unhealthy = [url for url, ok in results.items() if not ok]
if unhealthy:
    print(f"✗ {len(unhealthy)} service(s) down: {unhealthy}")
else:
    print("✓ Whole stack is healthy")
```

1. Each iteration blocks until that request completes before the next one even starts. The CPU is idle almost the entire time, waiting on the network.

That idle time is the tell. This is an **I/O-bound** problem (the bottleneck is waiting on other machines to respond, not computing anything), and I/O-bound problems are exactly what threads are good at.

---

## Checking Them All at Once with Threads

`concurrent.futures.ThreadPoolExecutor` runs multiple calls to `check_one()` on separate threads, so the waiting overlaps instead of stacking up:

```python title="Concurrent health check with ThreadPoolExecutor" linenums="1"
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed

SERVICES = [
    "http://auth.internal/health",
    "http://billing.internal/health",
    "http://orders.internal/health",
    # ... 37 more
]


def check_one(url):
    try:
        resp = requests.get(url, timeout=3)
        return url, resp.status_code == 200
    except requests.exceptions.RequestException:
        return url, False


results = {}
with ThreadPoolExecutor(max_workers=20) as pool:  # (1)!
    futures = {pool.submit(check_one, url): url for url in SERVICES}
    for future in as_completed(futures):  # (2)!
        name, healthy = future.result()
        results[name] = healthy

unhealthy = [url for url, ok in results.items() if not ok]
if unhealthy:
    print(f"✗ {len(unhealthy)} service(s) down: {unhealthy}")
else:
    print("✓ Whole stack is healthy")
```

1. `max_workers=20` caps how many requests are in flight at once: unbounded concurrency against 40 internal services is its own way to cause an incident.
2. `as_completed()` yields each result as soon as it finishes, not in submission order: the fastest service reports first instead of waiting behind whichever URL happened to be listed earlier.

Forty checks now take about as long as the slowest one, not the sum of all forty: with twenty workers, two rounds of requests at most. Even when every service hangs to its 3-second timeout, the run finishes in about 6 seconds instead of 120.

### Why This Actually Works: the GIL Steps Aside for I/O

Python's GIL, covered in depth in **[Processes and Threads (cs.bradpenney.io)](https://cs.bradpenney.io/efficiency/systems/processes_and_threads/)**, means that in the standard build of Python only one thread in a process executes Python bytecode at a time. That sounds like it should rule out any benefit from threading at all. It doesn't, for one specific reason: a thread that's blocked waiting on network I/O releases the GIL while it waits.

`requests.get()` spends nearly all of its time inside that blocked, GIL-released state: the socket is waiting on a reply, not running Python. That's the window every other thread in the pool uses to make progress. Twenty threads can all be legitimately blocked on twenty different sockets at once; the GIL only matters for the brief moments a thread is actually executing Python bytecode, and for an I/O-bound function like this one, that's a small fraction of its total runtime.

---

## What Threads Don't Fix: CPU-Bound Work

Health checks aren't the only thing you'd run against a stack. Say each service also exposes its live config, and you want to catch drift by comparing it against a known-good baseline: the same comparison **[Did the Config Change?](../day_one/comparing_configs.md)** builds for one service, now run across all forty. The `find_differences()` function is imported from that page's `compare_json.py`, not copied:

```python title="Fetching and diffing configs across the stack" linenums="1"
from concurrent.futures import ThreadPoolExecutor

import requests

from compare_json import find_differences, load_json

CONFIGS = {  # (1)!
    "http://auth.internal/config": "baselines/auth.json",
    "http://billing.internal/config": "baselines/billing.json",
    # ... 38 more
}


def check_drift(item):
    url, baseline_path = item
    expected = load_json(baseline_path)
    resp = requests.get(url, timeout=3)
    resp.raise_for_status()
    return url, find_differences(expected, resp.json())  # (2)!


with ThreadPoolExecutor(max_workers=20) as pool:
    results = dict(pool.map(check_drift, CONFIGS.items()))  # (3)!

for url, diffs in results.items():
    print(f"{'✗' if diffs else '✓'} {url}: {len(diffs)} difference(s)")
```

1. Each service's live config URL, mapped to the known-good baseline committed alongside the deploy manifests.
2. The fetch is I/O-bound; `find_differences()` (walking two dicts, comparing keys, recursing into nested ones) is pure Python doing CPU work.
3. `pool.map()` returns results in input order, and re-raises a worker's exception when its result is reached, so an unreachable service stops the run with a traceback rather than vanishing.

Fetching each config is I/O-bound, so the threads help there exactly as they did for the health check. For typical service configs (a few dozen keys), the diff is trivial and nothing else matters. It starts to matter once the configs are large (hundreds of services' worth of feature flags, deeply nested generated manifests), where the diff itself becomes measurable CPU time, and threads stop helping.

Here is that effect measured: four large configs (60,000 entries each), four workers, Python 3.14.11 (the standard build, with the GIL) on a 16-core laptop, the median of three runs:

| Approach | Diff configs already in memory | Each worker loads its own configs |
|:---------|:-------------------------------|:----------------------------------|
| Sequential | 1.0 s | 2.1 s |
| Threads | 1.1 s | 2.3 s |
| Processes | 1.7 s | 0.6 s |

The thread column is the GIL doing what it's designed to do: only one thread executes Python bytecode at a time, and `find_differences()` never blocks on anything that would release it. Four threads computing four diffs take turns, with the cost of switching between them on top of the same total work, so they're never meaningfully faster than sequential and often a little slower. The process column needs the next section to explain, including why it loses in the first case and wins by more than three times in the second.

## Multiprocessing: Separate Processes, Separate GILs

`concurrent.futures.ProcessPoolExecutor` has the same interface as `ThreadPoolExecutor`, but each worker is a separate operating system process with its own Python interpreter and its own GIL. Four processes really do run four diffs on four CPU cores at the same time. The drift check changes in exactly two places:

```python title="Parallel config diffing with ProcessPoolExecutor" linenums="1"
from concurrent.futures import ProcessPoolExecutor

import requests

from compare_json import find_differences, load_json

CONFIGS = {
    "http://auth.internal/config": "baselines/auth.json",
    "http://billing.internal/config": "baselines/billing.json",
    # ... 38 more
}


def check_drift(item):  # (1)!
    url, baseline_path = item
    expected = load_json(baseline_path)
    resp = requests.get(url, timeout=3)
    resp.raise_for_status()
    return url, find_differences(expected, resp.json())


if __name__ == "__main__":  # (2)!
    with ProcessPoolExecutor(max_workers=4) as pool:  # (3)!
        results = dict(pool.map(check_drift, CONFIGS.items()))

    for url, diffs in results.items():
        print(f"{'✗' if diffs else '✓'} {url}: {len(diffs)} difference(s)")
```

1. The worker function must be defined at the top level of the module, so each worker process can import it by name. It receives only a URL and a file path, and returns only the list of differences.
2. The `if __name__ == "__main__":` guard is required wherever worker processes start by re-importing your script: the `spawn` start method (the default on Windows and macOS) and `forkserver` (the default on Linux since Python 3.14). Without it, each new process re-runs the whole module and tries to start its own pool.
3. Size a process pool to the CPU cores you can spare (`os.cpu_count()` is the ceiling); a process per service, as with threads, would just make them queue for cores.

The two columns of the measurement are the whole lesson. Unlike threads, which share memory for free, processes share nothing: every argument and every return value is serialized (`pickle`d), sent to the other process, and rebuilt there. Starting the processes costs time too. In the first column, the large configs were built in the parent and shipped to the workers, and pickling them cost more than the parallel diffing saved: processes came out *slower* than doing nothing in parallel at all. In the second, each worker fetched and loaded its own configs and returned only the result, so almost nothing crossed the process boundary, and four cores did the work in under a third of the time.

So multiprocessing pays off in proportion to how heavy the computation is *relative to* how much data has to cross the process boundary. Send each worker the smallest description of its job (a URL, a path), let it fetch its own data, and return a summary rather than the data itself.

!!! info "Free-threaded Python"

    Python 3.13 added an optional *free-threaded* build without the GIL ([PEP 703](https://peps.python.org/pep-0703/)), and 3.14 made it officially supported. In that build, threads can run Python bytecode on several cores at once, and the thread column above would look more like the process column. It ships as a separate interpreter (`python3.14t`), and the standard build that distributions and the python.org installers default to still has the GIL, so measure on the interpreter you actually deploy. `sys._is_gil_enabled()` reports which one you're running.

---

## Choosing Between Threads and Processes

The measurements reduce to a short decision table:

| Situation | Use |
|:----------|:----|
| Waiting on network calls (HTTP requests, database queries) | `ThreadPoolExecutor`: the GIL releases during the wait |
| Heavy pure-Python computation where each worker can fetch or load its own input | `ProcessPoolExecutor`: sidesteps the GIL entirely |
| Heavy computation on large data that already sits in the parent process | Measure first: pickling the data across can cost more than the parallelism saves |
| Light computation on small inputs | Neither: process startup and serialization overhead cost more than sequential execution saves |

The fastest way to get this wrong is guessing. If a change to `max_workers` doesn't move the needle, the bottleneck probably isn't where you assumed: time each stage with `time.perf_counter()`, or profile with `python -m cProfile`, before reaching for a bigger pool.

---

## Practice Exercises

??? question "Exercise 1: Threads or processes?"
    You're writing a script that downloads 100 log files from Amazon S3 (Simple Storage Service), then searches each one for a specific error pattern in Python. Which part benefits from `ThreadPoolExecutor`, which from `ProcessPoolExecutor`, and why?

    ??? tip "Solution"

        The download step is I/O-bound: each request spends its time waiting on S3 to respond, so `ThreadPoolExecutor` overlaps those waits. Searching the downloaded content line by line in Python is CPU-bound, so if that step is slow enough to matter, `ProcessPoolExecutor` is the one that parallelizes it, and the measurements above say how: give each worker a file *path* on local disk and have it return only the matches, rather than passing it the file's contents. In practice, thread the downloads, then decide on the search step by measuring whether it's actually the bottleneck; for 100 small files it may not be worth the process overhead at all.

??? question "Exercise 2: Reading the timing pattern"
    You benchmark a function with `ThreadPoolExecutor` and it's about 5% *slower* than calling it sequentially, using 8 workers on an 8-core machine. What does that result tell you about the function?

    ??? tip "Solution"

        It's a strong signal the function is CPU-bound pure Python that doesn't release the GIL: if it did any meaningful blocking I/O, or called into a C extension that releases the GIL during its work (`hashlib` does for large inputs, as do many `numpy` operations), threading would show a real speedup instead. The 5% slowdown is the cost of switching between threads that are all waiting for the same GIL, with none of them making faster progress for it. That's the case `ProcessPoolExecutor` exists for, provided each worker's input and output are small enough that pickling them doesn't eat the gain (or, on a free-threaded build, the case where threads would start to help).

---

## Quick Recap

| Concept | What It Does |
|:--------|:--------------|
| `ThreadPoolExecutor` | Runs calls on separate threads; helps when work is I/O-bound (the GIL releases during blocking waits) |
| `ProcessPoolExecutor` | Runs calls on separate operating system processes, each with its own GIL; helps for CPU-bound pure-Python work |
| `as_completed()` | Yields results as they finish, not in submission order |
| `pool.map()` | Simplest fan-out when you don't need results in completion order |
| `if __name__ == "__main__":` | Required around code that starts a `ProcessPoolExecutor`, to avoid runaway re-imports |
| Process overhead | Startup cost + pickling arguments/results: only worth it when the computation is heavy relative to the data that crosses |
| Free-threaded build | Optional GIL-free Python (3.13+, supported from 3.14); measure on the interpreter you deploy |

---

## What's Next

- **[Processes and Threads](https://cs.bradpenney.io/efficiency/systems/processes_and_threads/)** on the Computer Science site — what the operating system does underneath both executors: scheduling, context switches, and the shared-memory trade-off that made pickling the deciding cost here.

## Further Reading

### Official Documentation

- [`concurrent.futures`](https://docs.python.org/3/library/concurrent.futures.html): `ThreadPoolExecutor` and `ProcessPoolExecutor` reference
- [`multiprocessing`](https://docs.python.org/3/library/multiprocessing.html): the lower-level module `ProcessPoolExecutor` is built on
- [Global interpreter lock](https://docs.python.org/3/glossary.html#term-global-interpreter-lock): the official glossary definition
- [Python support for free threading](https://docs.python.org/3/howto/free-threading-python.html): installing and checking the GIL-free build

### Exploring Computer Science

- [Processes and Threads](https://cs.bradpenney.io/efficiency/systems/processes_and_threads/): the GIL, context switching, and the shared-memory trade-off this article's threading behavior comes from

### On This Site

- [Is It Still Up?](../day_one/health_check.md): the single-service poller this article extends to a whole stack
- [Did the Config Change?](../day_one/comparing_configs.md): the `find_differences()` diff logic used in the CPU-bound example
