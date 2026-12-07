#!/usr/bin/env python3
"""Figures for the published Day One and Essentials articles.

Values are the articles' own: wait_for_health(timeout=120, interval=5) with a
3-second request timeout; ThreadPoolExecutor(max_workers=10) and as_completed();
run() exiting with the command's own return code; the compare_json.py output
(database.connection.timeout 30 -> 5, feature_flags.new_checkout missing).
The fleet timing bars are illustrative and labelled so.

Usage:
    python3 illustrations/python_figs.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kit import BLUE, PURPLE, TEAL, YELLOW, arrow, card, chooser, code, curve, halo, node  # noqa: E402
from style3d import (AMBER, AMBER_LIGHT, GREEN, MUTED, RED, TEXT, box3d, common_defs,  # noqa: E402
                     panel, render_all, shade, svg, text)

IMG = HERE.parent / "docs" / "images"
GREY = "#718096"


def frame(w, h, title):
    return [common_defs(), panel(15, 15, w - 30, h - 30), text(w / 2, 48, title, 16, AMBER_LIGHT, weight="bold")]


def label(x, y, s, col, size=11, anchor="middle", **kw):
    return halo(text(x, y, s, size, col, anchor, **kw))


def diamond(parts, x, y, lines, col=YELLOW, rw=110, rh=42):
    parts.append(f'<path d="M{x},{y - rh} L{x + rw},{y} L{x},{y + rh} L{x - rw},{y} Z" fill="{shade(col, -0.6)}" '
                 f'stroke="{col}" stroke-width="2"/>')
    for k, ln in enumerate(lines):
        parts.append(text(x, y + 4 + (k - (len(lines) - 1) / 2) * 16, ln, 11, col, weight="bold"))


# day_one/setup.md -----------------------------------------------------------------------------------------------
def isolation():
    w, h = 900, 400
    parts = frame(w, h, "A virtual environment keeps your libraries away from the system's Python")
    parts.append(f'<rect x="40" y="80" width="370" height="260" rx="14" fill="{RED}" fill-opacity="0.05" '
                 f'stroke="{RED}" stroke-width="2"/>')
    parts.append(text(60, 104, "Your operating system", 13, RED, "start", weight="bold"))
    parts.append(card(70, 130, 310, 56, GREY, 0.15))
    parts.append(text(225, 154, "System Python", 13, TEXT, weight="bold"))
    parts.append(text(225, 172, "the OS's own interpreter", 10, MUTED, italic=True))
    parts.append(arrow(225, 188, 225, 222, GREY, wdt=2.5))
    parts.append(card(70, 226, 310, 56, RED, 0.12))
    parts.append(text(225, 250, "Critical OS tools", 13, TEXT, weight="bold"))
    parts.append(text(225, 268, "package manager, system scripts", 10, MUTED, italic=True))
    parts.append(text(225, 318, "Install into this and you can break the OS.", 11, RED, italic=True))
    parts.append(f'<line x1="450" y1="90" x2="450" y2="330" stroke="{AMBER}" stroke-width="5" stroke-dasharray="12 8"/>')
    parts.append(label(450, 360, "isolated", AMBER_LIGHT, 12, weight="bold"))
    parts.append(f'<rect x="490" y="80" width="370" height="260" rx="14" fill="{GREEN}" fill-opacity="0.06" '
                 f'stroke="{GREEN}" stroke-width="2"/>')
    parts.append(text(510, 104, "Your virtual environment", 13, GREEN, "start", weight="bold"))
    for k, (t, s, col) in enumerate((("Your script", "", BLUE), ("Local Python binary", "", TEAL),
                                     ("Local libraries", "requests, pyyaml", GREEN))):
        y = 124 + k * 70
        parts.append(card(520, y, 310, 50, col, 0.15))
        parts.append(text(675, y + (22 if s else 30), t, 13, TEXT, weight="bold"))
        if s:
            parts.append(code(675, y + 40, s, AMBER_LIGHT, 11))
        if k < 2:
            parts.append(arrow(675, y + 52, 675, y + 68, col, wdt=2))
    parts.append(text(675, 334, "Delete the folder and the system is untouched.", 11, GREEN, italic=True))
    return svg(w, h, "\n".join(parts),
               "Two isolated worlds. Your operating system has the system Python, which its critical tools, the package "
               "manager and system scripts, depend on: install into it and you can break the OS. Your virtual "
               "environment has your script, a local Python binary and local libraries such as requests and pyyaml: "
               "delete the folder and the system is untouched.")


# day_one/run_everywhere.md --------------------------------------------------------------------------------------
def thread_pool():
    w, h = 900, 430
    parts = frame(w, h, "A thread pool overlaps the waiting: the fleet takes as long as its slowest server")
    x0, sc = 170, 52
    jobs = (("app-01", 3.0, True), ("app-02", 2.2, True), ("app-03", 3.6, False))
    parts.append(text(40, 100, "Sequential", 13, GREY, "start", weight="bold"))
    t = 0
    for k, (n, d, ok) in enumerate(jobs):
        y = 116 + k * 26
        col = GREEN if ok else RED
        parts.append(f'<rect x="{x0 + t * sc}" y="{y}" width="{d * sc - 2}" height="20" rx="4" fill="{shade(col, -0.45)}" '
                     f'stroke="{col}"/>')
        parts.append(code(x0 - 12, y + 15, n, TEXT, 11, "end"))
        t += d
    parts.append(f'<line x1="{x0 + t * sc}" y1="108" x2="{x0 + t * sc}" y2="200" stroke="{GREY}" stroke-dasharray="4 3"/>')
    parts.append(text(x0 + t * sc + 8, 140, "done", 11, GREY, "start", italic=True))
    parts.append(text(40, 236, "ThreadPoolExecutor", 13, BLUE, "start", weight="bold"))
    parts.append(code(40, 252, "max_workers=10", MUTED, 10, "start"))
    order = sorted(jobs, key=lambda j: j[1])
    for k, (n, d, ok) in enumerate(jobs):
        y = 266 + k * 26
        col = GREEN if ok else RED
        parts.append(f'<rect x="{x0}" y="{y}" width="{d * sc - 2}" height="20" rx="4" fill="{shade(col, -0.45)}" '
                     f'stroke="{col}"/>')
        parts.append(code(x0 - 12, y + 15, n, TEXT, 11, "end"))
        rank = [j[0] for j in order].index(n) + 1
        parts.append(text(x0 + 3.6 * sc + 14, y + 15, f"{'✓ passed' if ok else '✗ failed'}, collected #{rank}", 11, col,
                          "start", weight="bold"))
    tp = max(d for _, d, _ in jobs)
    parts.append(f'<line x1="{x0 + tp * sc}" y1="258" x2="{x0 + tp * sc}" y2="350" stroke="{BLUE}" stroke-dasharray="4 3"/>')
    parts.append(text(x0 + tp * sc + 14, 352, "done: then print the summary", 11, BLUE, "start", italic=True))
    parts.append(f'<line x1="{x0}" y1="368" x2="{x0 + 9 * sc}" y2="368" stroke="{GREY}"/>')
    parts.append(text(x0 + 4.5 * sc, 386, "time (illustrative)", 10, MUTED, italic=True))
    parts.append(text(w / 2, 410, "as_completed() hands results back in finishing order, so fast servers report first.",
                      11, TEXT))
    return svg(w, h, "\n".join(parts),
               "Checking three servers, app-01, app-02 and app-03, with illustrative timings. Sequentially, each check "
               "waits for the one before, and the total is the sum. With a ThreadPoolExecutor of max_workers=10, all "
               "three run at once and the fleet finishes when the slowest server does: app-02 passes and is collected "
               "first, app-01 passes second, and app-03 fails third. as_completed() hands results back in finishing "
               "order, then the summary prints.")


# day_one/parsing_logs.md ----------------------------------------------------------------------------------------
def finding_vs_understanding():
    w, h = 900, 440
    parts = frame(w, h, "grep finds lines; Python turns them into an answer")
    parts.append(f'<rect x="40" y="80" width="300" height="320" rx="14" fill="{GREY}" fill-opacity="0.05" '
                 f'stroke="{GREY}" stroke-width="2"/>')
    parts.append(text(190, 104, "The grep way: finding", 13, GREY, weight="bold"))
    parts.append(card(90, 124, 200, 40, GREY, 0.12))
    parts.append(text(190, 149, "Log file", 12, TEXT, weight="bold"))
    parts.append(arrow(190, 166, 190, 190, GREY, wdt=2))
    parts.append(card(90, 194, 200, 40, GREY, 0.12))
    parts.append(code(190, 219, "grep ERROR", TEXT, 12, weight="bold"))
    parts.append(arrow(190, 236, 190, 260, GREY, wdt=2))
    for k in range(5):
        parts.append(f'<rect x="{80 + k * 3}" y="{266 + k * 18}" width="200" height="14" rx="3" fill="{shade(RED, -0.6)}" '
                     f'stroke="{RED}" stroke-opacity="0.5"/>')
    parts.append(text(190, 378, "hundreds of lines, no answer", 11, MUTED, italic=True))
    parts.append(f'<rect x="370" y="80" width="490" height="320" rx="14" fill="{GREEN}" fill-opacity="0.05" '
                 f'stroke="{GREEN}" stroke-width="2"/>')
    parts.append(text(615, 104, "The Python way: understanding", 13, GREEN, weight="bold"))
    parts.append(card(400, 124, 140, 40, GREY, 0.12))
    parts.append(text(470, 149, "Log file", 12, TEXT, weight="bold"))
    parts.append(arrow(542, 144, 572, 144, BLUE, wdt=2))
    parts.append(card(576, 124, 160, 40, BLUE, 0.15))
    parts.append(text(656, 149, "Parse and filter", 12, BLUE, weight="bold"))
    outs = (("Count by component", PURPLE), ("Find the time window", TEAL), ("Calculate the error rate", YELLOW))
    for k, (t, col) in enumerate(outs):
        x = 400 + k * 150
        parts.append(curve(f"M656,166 C656,190 {x + 65},186 {x + 65},206", col, wdt=2))
        parts.append(card(x, 210, 140, 48, col, 0.15))
        parts.append(text(x + 70, 239, t, 11, col, weight="bold"))
        parts.append(curve(f"M{x + 70},260 C{x + 70},286 615,280 615,300", col, wdt=2))
    parts.append(f'<circle cx="615" cy="330" r="60" fill="url(#glow)"/>')
    parts.append(card(505, 304, 220, 50, GREEN, 0.2))
    parts.append(text(615, 334, "Actionable summary", 13, GREEN, weight="bold"))
    parts.append(text(615, 380, "which component, since when, how bad", 11, MUTED, italic=True))
    return svg(w, h, "\n".join(parts),
               "Two ways to read a log file. The grep way, finding: grep ERROR returns hundreds of matching lines and "
               "no answer. The Python way, understanding: parse and filter the file, then count errors by component, "
               "find the time window and calculate the error rate, and combine them into an actionable summary: which "
               "component, since when, how bad.")


# essentials/yaml.md ---------------------------------------------------------------------------------------------
def choose_library():
    h = 280
    parts = frame(900, h, "Which YAML library? It depends on who else edits the file")
    chooser(parts, 40, None, "Do humans edit\nthis file too?",
            (("yes", "ruamel.yaml", "round-trips: comments and order preserved", GREEN),
             ("no", "PyYAML", "simpler; comments are lost on write", BLUE)),
            qw=210, tx=480, tw=380, top=90, gap=96)
    return svg(900, h, "\n".join(parts),
               "Choosing a YAML library. Do humans edit this file too? Yes: ruamel.yaml, which round-trips the file "
               "with comments and order preserved. No: PyYAML, which is simpler but loses comments when it writes.")


# day_one/comparing_configs.md -----------------------------------------------------------------------------------
def structural_diff():
    w, h = 900, 470
    parts = frame(w, h, "Comparing structure, not text: walk both trees key by key")
    trees = ((60, "expected.json", (("database", 0, None), ("connection", 1, None), ("host", 2, "\"db-01\""),
                                    ("timeout", 2, "30"), ("feature_flags", 0, None), ("new_checkout", 1, "true")), BLUE),
             (480, "actual.json", (("database", 0, None), ("connection", 1, None), ("host", 2, "\"db-01\""),
                                   ("timeout", 2, "5"), ("feature_flags", 0, None)), PURPLE))
    rows = {}
    for x, name, keys, col in trees:
        parts.append(card(x, 80, 360, 290, col, 0.06))
        parts.append(code(x + 20, 106, name, col, 13, "start", weight="bold"))
        for k, (key, depth, val) in enumerate(keys):
            y = 140 + k * 36
            rows[(name, key)] = y
            kx = x + 30 + depth * 30
            if depth:
                parts.append(f'<path d="M{kx - 18},{y - 26} v20 h12" fill="none" stroke="{GREY}"/>')
            parts.append(code(kx, y, key + (":" if val is not None else ""), TEXT, 12, "start", weight="bold"))
            if val is not None:
                parts.append(code(kx + len(key) * 7.5 + 16, y, val, AMBER_LIGHT, 12, "start"))
    marks = (("timeout", "CHANGED", "database.connection.timeout: 30 → 5", YELLOW),
             ("new_checkout", "MISSING", "feature_flags.new_checkout", RED))
    for key, kind, path, col in marks:
        y = rows[("expected.json", key)]
        parts.append(f'<rect x="70" y="{y - 18}" width="340" height="26" rx="6" fill="none" stroke="{col}" '
                     f'stroke-width="2"/>')
        if ("actual.json", key) in rows:
            parts.append(f'<rect x="490" y="{y - 18}" width="340" height="26" rx="6" fill="none" stroke="{col}" '
                         f'stroke-width="2"/>')
            parts.append(curve(f"M412,{y - 5} L488,{y - 5}", col, wdt=2, head=False))
        else:
            parts.append(f'<rect x="490" y="{y - 18}" width="340" height="26" rx="6" fill="none" stroke="{col}" '
                         f'stroke-width="2" stroke-dasharray="5 4"/>')
            parts.append(text(660, y, "(absent)", 11, col, italic=True))
        parts.append(label(450, y - 22, kind, col, 11, weight="bold"))
    parts.append(text(w / 2, 400, "Nested dicts recurse with a dotted path; formatting and key order never count.", 12, TEXT))
    parts.append(text(w / 2, 420, "Three reports: MISSING (expected only), UNEXPECTED (actual only), CHANGED (values differ).",
                      11, MUTED, italic=True))
    return svg(w, h, "\n".join(parts),
               "Comparing expected.json and actual.json as trees, key by key. database.connection.host is \"db-01\" in "
               "both and matches. database.connection.timeout is 30 in expected and 5 in actual: CHANGED. "
               "feature_flags.new_checkout is true in expected and absent in actual: MISSING. Nested dicts recurse "
               "with a dotted path; formatting and key order never count. The three reports are MISSING, expected "
               "only; UNEXPECTED, actual only; and CHANGED, values differ.")


# day_one/wrapping_bash.md ---------------------------------------------------------------------------------------
def run_wrapper():
    w, h = 900, 440
    parts = frame(w, h, "run(): log it, run it, and decide what a failure means")
    parts.append(card(40, 90, 200, 50, BLUE, 0.15))
    parts.append(code(140, 112, "run(command)", BLUE, 13, weight="bold"))
    parts.append(text(140, 130, "logs  → command", 10, MUTED, italic=True))
    parts.append(arrow(242, 115, 296, 115, BLUE, wdt=2.5))
    parts.append(card(300, 90, 200, 50, TEAL, 0.15))
    parts.append(code(400, 120, "subprocess.run", TEAL, 13, weight="bold"))
    parts.append(arrow(400, 142, 400, 172, GREY, wdt=2.5))
    diamond(parts, 400, 214, ("return code?",))
    parts.append(arrow(512, 214, 640, 214, GREEN, wdt=2.5))
    parts.append(label(576, 204, "0", GREEN, 13, weight="bold"))
    parts.append(card(644, 188, 210, 52, GREEN, 0.15))
    parts.append(text(749, 210, "Success", 13, GREEN, weight="bold"))
    parts.append(text(749, 228, "log the output", 10, MUTED, italic=True))
    parts.append(arrow(400, 258, 400, 290, RED, wdt=2.5))
    parts.append(label(414, 280, "non-zero", RED, 11, "start", weight="bold"))
    diamond(parts, 400, 330, ("check=True?",), col=PURPLE)
    parts.append(arrow(290, 330, 214, 330, RED, wdt=2.5))
    parts.append(label(252, 320, "yes (default)", RED, 11, weight="bold"))
    parts.append(card(40, 300, 170, 64, RED, 0.15))
    parts.append(text(125, 322, "log ✗ failed, then", 11, TEXT, weight="bold"))
    parts.append(code(125, 342, "sys.exit(returncode)", RED, 11, weight="bold"))
    parts.append(text(125, 358, "keeps the original code", 9, MUTED, italic=True))
    parts.append(arrow(512, 330, 640, 330, YELLOW, wdt=2.5))
    parts.append(label(576, 320, "no", YELLOW, 12, weight="bold"))
    parts.append(card(644, 304, 210, 52, YELLOW, 0.15))
    parts.append(text(749, 326, "Return the result", 13, YELLOW, weight="bold"))
    parts.append(text(749, 344, "the caller decides", 10, MUTED, italic=True))
    parts.append(arrow(749, 242, 749, 300, GREEN, wdt=2))
    parts.append(text(w / 2, 406, "The default fails loudly; check=False is for commands whose failure you expect.", 12, TEXT))
    return svg(w, h, "\n".join(parts),
               "The run() wrapper. It logs the command, then calls subprocess.run. Return code 0: success, log the "
               "output and return the result to the caller. Non-zero: if check=True, the default, log the failure and "
               "call sys.exit with the command's own return code; if check=False, return the result and let the caller "
               "decide.")


# day_one/health_check.md ----------------------------------------------------------------------------------------
def poll_loop():
    w, h = 900, 460
    parts = frame(w, h, "wait_for_health(): poll until healthy, or until the deadline passes")
    parts.append(card(40, 92, 210, 50, BLUE, 0.15))
    parts.append(code(145, 114, "timeout=120", BLUE, 12, weight="bold"))
    parts.append(code(145, 132, "interval=5", BLUE, 12, weight="bold"))
    parts.append(arrow(252, 117, 306, 117, BLUE, wdt=2.5))
    parts.append(card(310, 92, 220, 50, TEAL, 0.15))
    parts.append(code(420, 114, "GET /health", TEAL, 12, weight="bold"))
    parts.append(text(420, 132, "3-second request timeout", 10, MUTED, italic=True))
    parts.append(arrow(420, 144, 420, 176, GREY, wdt=2.5))
    diamond(parts, 420, 218, ("Response?",))
    parts.append(arrow(532, 218, 640, 218, GREEN, wdt=2.5))
    parts.append(label(586, 208, "HTTP 200", GREEN, 11, weight="bold"))
    parts.append(f'<circle cx="750" cy="218" r="60" fill="url(#glow)"/>')
    parts.append(card(644, 192, 210, 52, GREEN, 0.18))
    parts.append(text(749, 214, "✓ Healthy", 13, GREEN, weight="bold"))
    parts.append(text(749, 232, "continue the deploy", 10, MUTED, italic=True))
    parts.append(arrow(420, 262, 420, 300, YELLOW, wdt=2.5))
    parts.append(text(436, 286, "HTTP 503, connection refused, or request timeout", 10, YELLOW, "start", italic=True))
    parts.append(card(300, 304, 240, 44, YELLOW, 0.12))
    parts.append(text(420, 331, "print status, wait 5 s", 12, YELLOW, weight="bold"))
    parts.append(arrow(420, 350, 420, 370, GREY, wdt=2))
    diamond(parts, 420, 404, ("elapsed ≥ 120 s?",), col=PURPLE, rw=100, rh=30)
    parts.append(curve("M320,404 C230,404 230,117 306,117", YELLOW, wdt=2.5, dash="6 4"))
    parts.append(label(236, 300, "no: poll again", YELLOW, 11, "end", weight="bold"))
    parts.append(arrow(522, 404, 640, 404, RED, wdt=2.5))
    parts.append(label(580, 394, "yes", RED, 11, weight="bold"))
    parts.append(card(644, 380, 210, 50, RED, 0.15))
    parts.append(text(749, 401, "✗ Did not recover", 13, RED, weight="bold"))
    parts.append(code(749, 419, "exit 1", TEXT, 11))
    return svg(w, h + 10, "\n".join(parts),
               "The wait_for_health polling loop, with timeout=120 and interval=5. Send GET /health with a 3-second "
               "request timeout. HTTP 200: healthy, continue the deploy. HTTP 503, connection refused or a request "
               "timeout: print the status and wait 5 seconds, then check whether 120 seconds have elapsed. No: poll "
               "again. Yes: did not recover, exit 1.")


FIGURES = {
    "setup": {"isolation.svg": isolation},
    "run_everywhere": {"thread_pool.svg": thread_pool},
    "parsing_logs": {"finding_vs_understanding.svg": finding_vs_understanding},
    "yaml": {"choose_library.svg": choose_library},
    "comparing_configs": {"structural_diff.svg": structural_diff},
    "wrapping_bash": {"run_wrapper.svg": run_wrapper},
    "health_check": {"poll_loop.svg": poll_loop},
}

if __name__ == "__main__":
    for folder, figs in FIGURES.items():
        render_all(figs, IMG / folder)
