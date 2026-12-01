#!/usr/bin/env python3
"""Render the HowTo's mocked terminal screens (images/01-07, 03b) as PNGs.
Usage: python3 -I docs/diagrams/make_screens.py images   (needs Pillow, DejaVu Sans Mono)
The plan (0042 CSV export) is made up; edit the text here and re-run."""
import sys
from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
FD = "/usr/share/fonts/truetype/dejavu/"
S = 2  # scale
FS = 15
F = ImageFont.truetype(FD + "DejaVuSansMono.ttf", FS * S)
FB = ImageFont.truetype(FD + "DejaVuSansMono-Bold.ttf", FS * S)
CW = F.getlength("M")
LH = 22 * S
PAD = 26 * S
W = 1040 * S

BG = (246, 245, 238)
COL = {
    "n": (40, 40, 40), "b": (20, 20, 20), "d": (125, 125, 120),
    "g": (30, 125, 60), "r": (176, 48, 48), "y": (150, 100, 10),
    "l": (60, 80, 170), "u": (255, 255, 255),
}
BAR = (160, 190, 120)


def render(name, title, lines, caption=None):
    h = PAD + 44 * S + len(lines) * LH + PAD
    im = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 40 * S], fill=BAR)
    d.text((PAD, 8 * S), title, font=FB, fill=(30, 40, 20))
    y = 40 * S + PAD // 2
    for ln in lines:
        if ln == "RULE":
            d.line([PAD, y + LH // 2, W - PAD, y + LH // 2], fill=(150, 150, 145), width=S)
            y += LH
            continue
        segs = ln if isinstance(ln, list) else [ln]
        # a line is (text, style) or list of such; plain str = normal
        x = PAD
        inp = len(segs) == 1 and isinstance(segs[0], tuple) and segs[0][1] == "u"
        if inp:
            d.rectangle([PAD - 8 * S, y - 3 * S, W - PAD + 8 * S, y + LH - 3 * S], fill=(35, 35, 35))
        for seg in segs:
            t, st = (seg, "n") if isinstance(seg, str) else seg
            font = FB if st in ("b", "u") else F
            d.text((x, y), t, font=font, fill=COL[st])
            x += CW * len(t)
        if x > W - PAD + 1:
            print("OVERFLOW", name, ln, file=sys.stderr)
        y += LH
    im.save(f"{OUT}/{name}.png", optimize=True)


def footer(prompt, workers):
    """Live status area under the input box: usage line, mode, one row per running worker."""
    out = [
        "RULE",
        [("> " + prompt, "d")],
        "RULE",
        [("Sonnet 5.5  ctx:41%  5h:23%  7d:34%", "d")],
        [(">> auto mode on", "y"), ("  (shift+tab to cycle) · ↓ to manage", "d")],
        "",
        [("● main", "b")],
    ]
    for label, secs, tok in workers:
        left = f"○ general-purpose  {label}"
        right = f"{secs}s · ↓ {tok}k tokens"
        pad = 100 - len(left) - len(right)
        out.append([(left + " " * pad + right, "d")])
    return out


# 1 ---------------------------------------------------------------------------
render("01-invoke-and-resolve", "Terminal: coordinator session", [
    ("> /plan-swarm 0042", "u"),
    "",
    [("●", "d"), " Resolved plan 0042 to ", ("docs/plans/0042-csv-export.md", "l"), " (active, not archived)."],
    "",
    [("Plan vs TODO.md   ", "b"), "9 tasks in both: 9 open, 0 done. In sync, task for task."],
    [("Working tree      ", "b"), "clean. Base ref: ", ("a1b2c3d", "l"), " on main."],
    [("Task graph        ", "b"), "9 open tasks: 6 dispatchable in 3 waves, 3 not dispatched."],
    "",
    [("Not dispatched", "b"), " (they need you, not a worker):"],
    "  - 0042.1  Phase 0: a decision only you can make (export format)",
    "  - 0042.8  live check against the staging system",
    "  - 0042.9  close-out (plan-bash)",
    "",
    [("Ordering found by reading the code, not the plan:", "y")],
    "  - tests/test_export.py is touched by 3 tasks, so one task owns it per wave",
    "  - the packaging test fails if cli.py imports a module the build file omits,",
    "    so cli.py and the build file change together, in one task",
])

# 2 ---------------------------------------------------------------------------
render("02-waves-and-go-ahead", "Terminal: coordinator session", [
    [("Plan 0042 · base a1b2c3d · integration branch swarm/0042 (nothing touches main)", "b")],
    "",
    [("Wave  Task     What                    Owned file(s)              Verify command", "b")],
    "  1    0042.2   routing tests           tests/test_routing.py      pytest tests/test_routing.py",
    "  1    0042.3   exporter tests          tests/test_export.py       pytest tests/test_export.py",
    "  2    0042.4   ADR 0010               docs/adr/0010-csv.md       docs format + link check",
    "  2    0042.5   exporter module         src/export.py              pytest tests/test_export.py",
    "  2    0042.6   how-to doc              docs/process/export.md     docs format + link check",
    "  3    0042.7   wire into the CLI       src/cli.py, pyproject      pytest -q (whole suite)",
    "",
    [("Needs you", "b"), " (reply to all in one message):"],
    "  [ ] 0042.1  confirm the export format decision (Phase 0), or tell me the answer",
    "  [ ] 0042.4, 0042.6  accept the generic docs check for the ADR and the how-to doc",
    "  [ ] 0042.8  the live check is yours, after the merge",
    "  [ ] 0042.9  plan-bash 0042 when everything else is done",
    "",
    [("Bounds", "b"), ": 6 tasks, max 3 workers per wave, 1 retry each, so at most 12 subagent runs."],
    "Model: this session's own. Uses subscription usage, no API key.",
    "",
    [("Shall I run it?  I have dispatched nothing and will not until you say so.", "y")],
    "",
    ("> yes, phase 0 is confirmed, run it", "u"),
])

# 3 ---------------------------------------------------------------------------
render("03-wave-dispatch", "Terminal: coordinator session", [
    [("●", "d"), " Phase 0 ticked in the plan and TODO.md, committed on swarm/0042 before dispatch,"],
    "  so every worker's base includes it.",
    "",
    [("●", "g"), " 3 background agents launched   (wave 2)"],
    "   ├ 0042.4  ADR 0010           worktree: swarm-0042-4",
    "   ├ 0042.5  exporter module    worktree: swarm-0042-5",
    "   └ 0042.6  how-to doc         worktree: swarm-0042-6",
    "",
    [("  Each brief is self-contained. A worker gets:", "d")],
    [("    - the task, word for word, plus the plan path", "d")],
    [("    - the file(s) it owns and nothing else it may touch", "d")],
    [("    - the verify command and the acceptance criteria", "d")],
    [("    - rules: do not edit the plan or TODO.md, commit with a Verified: line,", "d")],
    [("      record any reading you chose where the brief is silent, never guess", "d")],
    "",
    [("  Workers do not see this conversation and do not tick anything.", "y")],
    "",
    [("* Waiting for 3 background agents to finish", "d")],
] + footer("wait for the workers, then verify wave 2", [
    ("0042.6  Writing the how-to doc", 31, "103.0"),
    ("0042.5  Writing the exporter module", 31, "102.4"),
    ("0042.4  Writing ADR 0010", 30, "98.7"),
]))

# 3b --------------------------------------------------------------------------
render("03b-wave-running", "Terminal: coordinator session", [
    [("●", "g"), " Wave 3 is running: one worker, in its own worktree. It was told to reset its"],
    "  branch to swarm/0042 first, because the remote main lacks the wave 1 and 2 commits.",
    "",
    [("Done already", "b")],
    "  - Wave 2 verified, ticked and committed on swarm/0042. Nothing on main, nothing pushed.",
    "  - Plan and TODO.md equal at 3 open, 6 done.",
    "",
    [("What I do when it finishes", "b")],
    "  - Merge its branch onto swarm/0042 and read the diff",
    "  - Run the verify command and the whole suite myself",
    "  - Tick the task in the plan and TODO.md, then report",
    "",
    [("I will not report anything about its result until the notification arrives.", "y")],
    "",
    [("* Waiting for 1 background agent to finish", "d")],
] + footer("wait for the worker, then verify wave 3", [
    ("0042.7  Wiring the exporter into the CLI", 46, "104.1"),
]))

# 4 ---------------------------------------------------------------------------
render("04-verify-wave-report", "Terminal: coordinator session", [
    [("●", "g"), " Wave 2 finished. Workers' claims were checked, not trusted."],
    "",
    [("Task     Worker claim                 My own run on the merged branch", "b")],
    "0042.4   format check prints OK       the same check: OK; 1 file, 75 lines",
    "0042.5   8 passed; suite 388 passed   8 passed; suite 388 passed; owned files only",
    "0042.6   links fine                   0 broken links in the main checkout",
    "",
    [("Diffs read: ", "b"), "each commit touches only its owned files; nothing edited in the plan,"],
    "TODO.md or index. Each commit carries a Verified: line and the claim in it is true.",
    "",
    [("Ticked: ", "b"), "0042.4, 0042.5, 0042.6 in the plan and in TODO.md (one commit each)."],
    "Plan and TODO.md section equal at 3 open, 6 done.  Nothing pushed.",
    "",
    [("Readings the workers chose where the brief was silent", "y"), " (yours to confirm):"],
    "  - 0042.5  an empty result writes a header-only file instead of raising",
    "  - 0042.6  the how-to assumes the exporter is merged before the first run",
    "",
    [("Next: wave 3 (0042.7, the CLI wiring). It is inside your go-ahead, so I am dispatching it", "y")],
    [("now. No reply needed; the readings above are collected for the final report.", "y")],
] + footer("(empty: nothing is asked of you)", []))

# 5 ---------------------------------------------------------------------------
render("05-finding-becomes-a-task", "Terminal: coordinator session", [
    [("●", "y"), " A design point came out of verifying wave 3 (not a failure):"],
    "  cli.py's new code path reaches the legacy reports module indirectly, through",
    "  an import in routing.py. The plan said that module must not be reachable.",
    "  The test only reads direct imports, so it passed.",
    "",
    [("I do not fix this myself (the coordinator does not implement), and I do not decide it", "n")],
    [("for you.  Recommendation: move the shared constants to a new module with no imports,", "n")],
    [("and add a check that starts a fresh interpreter and inspects loaded modules.", "n")],
    "",
    [("Shall I add this as task 0042.10 and run it as wave 4?", "y")],
    "",
    ("> yes, add it and run it", "u"),
    "",
    [("●", "g"), " Added 0042.10 to the plan and to TODO.md (one commit; 4 open, 7 done) before"],
    "  dispatching, so the plan stays the source of truth.",
    [("●", "g"), " 1 background agent launched   (wave 4)"],
    "   └ 0042.10  decouple shared constants; add runtime import check",
])

# 6 ---------------------------------------------------------------------------
render("06-final-report", "Terminal: coordinator session", [
    [("Plan 0042 · integration branch swarm/0042 · 37 commits ahead of main · not pushed", "b")],
    "",
    [("Task     Status          Commit", "b")],
    "0042.2   done            7fe024b",
    "0042.3   done            d6da990",
    "0042.4   done            63f9cb5",
    "0042.5   done            bdb58f0",
    "0042.6   done            dc40726",
    "0042.7   done            68172a2",
    "0042.10  done            644b960   (added during the run, with your yes)",
    "0042.1   not dispatched  Phase 0, ticked by you before the run",
    "0042.8   not dispatched  live check, yours",
    "0042.9   not dispatched  close-out, plan-bash",
    "",
    [("Needs you", "b"), ":"],
    "  [ ] confirm or change the 6 readings the workers chose (listed above)",
    "  [ ] go-ahead to merge swarm/0042 into main (I propose, you decide)",
    "  [ ] run the live check, then reply with what you saw",
    "  [ ] then run: plan-bash 0042",
    "",
    [("Full suite on the merged branch: 416 passed. Run state file deleted (all done).", "d")],
])

# 7 ---------------------------------------------------------------------------
render("07-plan-bash-report", "Terminal: coordinator session", [
    ("> /plan-bash 0042", "u"),
    "",
    [("●", "d"), " Resolved exactly one plan: docs/plans/0042-csv-export.md (not archived)."],
    "",
    [("Plan vs TODO.md  ", "b"), "10 tasks in both: 1 open, 9 done. In sync."],
    "",
    [("Classification", "b")],
    "  - 8 done, verified against the code, the tests and the merged commits",
    "  - 1 done on your observation (the live check): reported as yours, counted as yours",
    "  - 1 open: the close-out itself",
    "  - 0 deferred, 0 dropped, 0 unverifiable",
    "",
    [("Found by checking, not by tests: ", "y"), "a test file docstring still said every test"],
    "was expected to fail; the plan's Open questions still read as open.",
    "",
    [("Links an archive would break: ", "b"), "ADR 0010, docs/index.md, the how-to doc."],
    "",
    [("Nothing has been edited. Archive plan 0042, accept ADR 0010, fix the docstring?", "y")],
    "",
    ("> yes, do all", "u"),
])
