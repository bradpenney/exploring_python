---
date: "2026-05-13 21:34"
title: "The Clean Setup: Stopping Python Hell Before It Starts"
description: "Set up Python for automation without touching the system interpreter: a supported version, a virtual environment per project, and a REPL to test ideas."
---

# The Clean Setup

!!! tip "Part of Day One"
    This is part of [Day One: Python for Platform Engineers](overview.md).

Before the first script comes one setup decision that's easy to get wrong: where your libraries get installed. Most Linux distributions ship a **system Python** that the operating system (OS) itself depends on: `firewalld`, `cloud-init`, and on Red Hat Enterprise Linux (RHEL) the `dnf` package manager are Python programs. Installing your own libraries into that interpreter can upgrade a package one of those tools needs, and break the tool.

This page sets up the alternative: a supported Python version, an isolated environment per project, and a scratchpad for trying ideas, so nothing you install can reach the OS.

---

## The Concept: Isolation

A virtual environment (venv) acts as a protective layer between your automation scripts and your operating system.

<figure markdown>
![Two isolated worlds. Your operating system has the system Python, which its critical tools, the package manager and system scripts, depend on: install into it and you can break the OS. Your virtual environment has your script, a local Python binary and local libraries such as requests and pyyaml: delete the folder and the system is untouched.](../images/setup/isolation.svg){ width="900" }
<figcaption>Your libraries live in a folder you can delete; the system Python never sees them.</figcaption>
</figure>

---

## 1. Don't Use System Python

If `which python3` prints `/usr/bin/python3`, that's the system Python (on macOS, `/usr/bin/python3` is a stub that offers to install Apple's developer tools; install Python from python.org or Homebrew instead).

**The rule:** never run `pip install` against the system Python. Debian, Ubuntu, and other distributions that adopt [PEP 668](https://peps.python.org/pep-0668/) enforce it: `pip install` outside a virtual environment fails with `error: externally-managed-environment`. Don't reach for `--break-system-packages`; the error is the safeguard working.

**Use a supported version.** The examples on this site run on any Python from 3.11 up; as of late 2026, 3.10 and older no longer get security fixes (see the [release status page](https://devguide.python.org/versions/)). Check with `python3 --version`. On RHEL 9, whose default `python3` is 3.9, install a newer one alongside it (`sudo dnf install python3.12`) and create your environments with `python3.12`.

---

## 2. Creating Your First Virtual Environment

A virtual environment is just a folder with a link back to the Python interpreter and its own `site-packages` folder, where libraries are installed. Creating one takes three commands:

```bash title="Creating a venv" linenums="1"
# 1. Create a directory for your automation project
mkdir my-scripts && cd my-scripts

# 2. Create the virtual environment (commonly named .venv)
python3 -m venv .venv

# 3. "Activate" it
source .venv/bin/activate
```

Once activated, your prompt usually changes to show `(.venv)`. Now `python` runs the interpreter through that folder, and `pip install requests` saves the library into `.venv/`, not your system folders. Deleting `.venv/` removes everything you installed.

??? tip "Faster tooling built on the same idea: `uv` and `pipx`"

    [`uv`](https://docs.astral.sh/uv/) creates and fills virtual environments much faster than `pip` (`uv venv`, `uv pip install`), and can manage Python versions too. [`pipx`](https://pipx.pypa.io/) installs Python command-line tools (such as `ansible-lint` or `yamllint`) each into its own hidden environment, so they're on your `PATH` without touching the system Python. Both use virtual environments underneath; learn `venv` first and they hold no surprises.

---

## 3. Dependency Management (The Requirements File)

In `bash`, if a script needs `jq`, you hope it's installed or add a check for it. In Python, you record your requirements in a file so your teammates (and your continuous integration and delivery, or CI/CD, pipeline) can rebuild the same environment.

```bash title="Managing dependencies" linenums="1"
# Install a library
pip install requests

# Save your current environment state
pip freeze > requirements.txt
```

When a teammate clones the repository, they create their own `.venv` and run `pip install -r requirements.txt`. `pip freeze` pins every package to an exact version, including the libraries your libraries pulled in, which is what makes the rebuild repeatable; rerun it whenever you add or upgrade a package.

---

## 4. The REPL: Your Scratchpad

The REPL (Read-Eval-Print Loop) is what you get when you type `python` (or `python3`) and press Enter. It's the equivalent of running commands directly in your terminal before putting them in a `.sh` file.

**Use the REPL when:**

- You aren't sure what a JSON (JavaScript Object Notation) response looks like
- You want to test a regex pattern
- You need to see if a specific `import` works

```pycon title="Testing in the REPL"
>>> import requests
>>> resp = requests.get("https://api.github.com/zen")
>>> resp.text
'Design for failure.'
```

The GitHub endpoint returns a random line each call, so your output will differ.

---

## Practice Problems

??? question "Practice Problem 1: The Install That Fails"

    On a fresh Ubuntu 24.04 server, `pip install requests` fails with `error: externally-managed-environment`. A teammate suggests adding `--break-system-packages`. What do you do instead, and why?

    ??? tip "Solution"

        Create a virtual environment and install into it: `python3 -m venv .venv`, `source .venv/bin/activate`, then `pip install requests`. The error is PEP 668 protecting the system Python that Ubuntu's own tools depend on; `--break-system-packages` turns that protection off and risks exactly the breakage it exists to prevent. (On Ubuntu, `python3 -m venv` needs the `python3-venv` package first.)

??? question "Practice Problem 2: Works on My Machine"

    Your script runs locally but fails in the CI/CD pipeline with `ModuleNotFoundError: No module named 'yaml'`. What's missing from the repository, and how do you fix it?

    ??? tip "Solution"

        The repository has no record of the dependency. Activate your venv, run `pip freeze > requirements.txt`, commit that file, and have the pipeline create a venv and run `pip install -r requirements.txt` before the script. (The module is `yaml`, but the package to install is `pyyaml`: `pip freeze` records the package name for you.)

## 5. Summary Checklist

This is the setup in one table:

| Action | Why |
|:-------|:----|
| **Use a supported Python (3.11+)** | Older versions get no security fixes |
| **Use `venv`** | Protects your OS from library conflicts |
| **`pip freeze > requirements.txt`** | Pins exact versions so CI/CD installs what you tested |
| **Use the REPL** | Fast feedback loop for testing logic fragments |
| **Add `.venv/` to `.gitignore`** | Never commit the environment itself, only the instructions to build it |

---

## What's Next

With a clean environment in place, the next question is when to use it at all:

- **[Why Python (Not Just Bash)](why_python.md)** — the decision framework for platform engineers.

## Further Reading

### Official Documentation

- [`venv`: creation of virtual environments](https://docs.python.org/3/library/venv.html) — what a virtual environment contains and how activation works.
- [Python Packaging User Guide: installing packages](https://packaging.python.org/en/latest/tutorials/installing-packages/) — `pip`, virtual environments, and requirements files.
- [PEP 668: externally managed environments](https://peps.python.org/pep-0668/) — why distributions now refuse system-wide `pip install`.
- [Status of Python versions](https://devguide.python.org/versions/) — which versions still get security fixes.
