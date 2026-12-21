---
date: "2025-06-04 10:14"
title: "Automation for Platform Engineers"
description: "Python automation for platform engineers and SREs: task-first guides to health checks, log parsing, config comparison, fleet checks, and parallel work."
---

<img src="images/exploring_python.png" alt="Exploring Python" class="img-responsive-right" width="300">

# Exploring Python

Platform automation starts in `bash`, and `bash` is the right tool for one-liners, pipelines, and quick shell glue. It stops scaling around the point where a 60-line deploy script needs real error handling, per-server results, or a test.

This site is Python for people who already work in a terminal. Not a programming primer, not syntax drills: real automation tasks, organized by the problem being solved.

## Who This Is For

It's written for platform engineers, site reliability engineers (SREs), and DevOps engineers who know `bash` and need Python to be useful for real work right away.

You don't need to know what a decorator is before you can write a health-check poller, or understand generators before you can parse a log file.

This site starts with the task. The Python comes with it.

## Where do you start?

The site is organized in tiers, each assuming the one before it:

<div class="grid cards two-col" markdown>

-   :material-flag-checkered: **Day One**

    ---

    Each article starts with a real task from platform work, with just enough Python to solve it and no syntax drills.

    [:octicons-arrow-right-24: Start with Day One](day_one/overview.md)

-   :material-package-variant: **Essentials**

    ---

    Core patterns for automation a team relies on: handling credentials safely and working with YAML (YAML Ain't Markup Language) manifests.

    [:octicons-arrow-right-24: Start with Essentials](essentials/overview.md)

-   :material-lightning-bolt: **Efficiency**

    ---

    Patterns for scripts at scale, starting with checking a whole stack of services in parallel, and when threads or processes are the right tool.

    [:octicons-arrow-right-24: Start with Efficiency](efficiency/overview.md)

</div>

## 🎯 Mastery *(in progress)* { #mastery-coming-soon }

Production Python for senior engineers. It will cover packaging tools for distribution, internal APIs, asynchronous operations, and the Kubernetes Python client.

---

If `bash` is getting in your way, start with [Day One](day_one/overview.md).

## Part of the BradPenney.io Network

This site is one of a family of technical learning sites, each covering its own layer:

- [Exploring Linux](https://linux.bradpenney.io) — the terminal fluency this site assumes you already have
- [Exploring Kubernetes](https://k8s.bradpenney.io) — the clusters, manifests, and `kubectl` commands these scripts automate
- [Exploring Software Development Tools](https://tools.bradpenney.io) — the terminal tooling that pairs with a Python workflow
- [Exploring Computer Science](https://cs.bradpenney.io) — the theory behind the data structures and algorithms you're already using

## Subscribe by RSS

New articles publish straight to the [RSS feed](https://python.bradpenney.io/feed_rss_created.xml), with no algorithm and no email required.

<a href="https://iheartrss.com/"><img src="https://iheartrss.com/iheartrss-dark.svg" alt="I ♥ RSS" width="88" height="31"></a>
