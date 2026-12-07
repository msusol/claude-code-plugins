#!/usr/bin/env python3
"""Fan-out summary for A/B arms, read from the logs the harness already keeps on the host.

usage: fanout.py RUNS_DIR NAME... [--json]      (run-ab.zsh fanout <name>... calls this)

For each arm NAME it reads:
  RUNS_DIR/NAME.session/**/<id>.jsonl                      the main thread's transcript(s)
  RUNS_DIR/NAME.session/**/<id>/subagents/agent-*.jsonl   one transcript per subagent, with agent-*.meta.json beside it
  RUNS_DIR/NAME.reviews/steps.csv                          step start/end times (wall clock)
  RUNS_DIR/NAME                                            the arm's repo (commit count)
and prints one row per arm: how many subagents ran, how many at once at the peak, how long they ran, and tokens.
Nothing here runs inside the container or touches the arm's folder except `git rev-list`. Standard library only.

"out tok/s" is output tokens divided by the arm's wall-clock time (steps.csv), so it includes tool time and waiting: it
compares arms on the same plan, it is not the model's decode speed (use a benchmark such as llama-benchy for that).
"""
import csv, json, subprocess, sys
from collections import Counter
from datetime import datetime
from pathlib import Path


def ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def read_log(path):
    """first/last timestamp, tokens, tool calls and model of one transcript. A message that the log repeats counts once."""
    r = {"first": None, "last": None, "in": 0, "out": 0, "cache_read": 0, "tool_calls": 0, "model": ""}
    seen = set()
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return r
    for line in lines:
        try:
            e = json.loads(line)
        except Exception:
            continue
        t = ts(e.get("timestamp")) if e.get("timestamp") else None
        if t:
            r["first"] = t if r["first"] is None else min(r["first"], t)
            r["last"] = t if r["last"] is None else max(r["last"], t)
        if e.get("type") != "assistant":
            continue
        m = e.get("message") or {}
        key = (m.get("id"), e.get("requestId"))
        if key[0] and key in seen:
            continue
        seen.add(key)
        u = m.get("usage") or {}
        r["in"] += u.get("input_tokens", 0) or 0
        r["out"] += u.get("output_tokens", 0) or 0
        r["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
        r["model"] = m.get("model") or r["model"]
        c = m.get("content")
        if isinstance(c, list):
            r["tool_calls"] += sum(1 for b in c if isinstance(b, dict) and b.get("type") == "tool_use")
    return r


def peak_concurrency(agents):
    pts = []
    for a in agents:
        if a["first"] and a["last"]:
            pts += [(a["first"], 1), (a["last"], -1)]
    cur = peak = 0
    for _, d in sorted(pts, key=lambda p: (p[0], p[1])):  # an end sorts before a start at the same instant
        cur += d
        peak = max(peak, cur)
    return peak


def wall_seconds(steps_csv):
    total = 0.0
    try:
        with open(steps_csv, newline="") as f:
            for row in csv.DictReader(f):
                a, b = ts(row.get("start")), ts(row.get("end"))
                if a and b and b >= a:
                    total += b - a
    except OSError:
        return None
    return total or None


def commits(run_dir):
    p = subprocess.run(["git", "-C", str(run_dir), "rev-list", "--count", "HEAD"], capture_output=True, text=True)
    return int(p.stdout.strip()) if p.returncode == 0 and p.stdout.strip().isdigit() else None


def summarize(runs_dir, name):
    runs = Path(runs_dir)
    sess = runs / f"{name}.session"
    res = {"arm": name, "found": sess.is_dir()}
    if not sess.is_dir():
        return res
    main_logs, agents = [], []
    for p in sorted(sess.rglob("*.jsonl")):
        if "subagents" in p.parts:
            meta = {}
            try:
                meta = json.loads(p.with_suffix(".meta.json").read_text())
            except Exception:
                pass
            a = read_log(p)
            a["type"] = meta.get("agentType") or "unknown"
            agents.append(a)
        else:
            main_logs.append(read_log(p))
    types = Counter(a["type"] for a in agents)
    main_out = sum(m["out"] for m in main_logs)
    sub_out = sum(a["out"] for a in agents)
    secs = [a["last"] - a["first"] for a in agents if a["first"] and a["last"]]
    wall = wall_seconds(runs / f"{name}.reviews" / "steps.csv")
    res.update({
        "subagents": len(agents),
        "by_type": dict(types),
        "peak_concurrency": peak_concurrency(agents),
        "agent_seconds_total": round(sum(secs), 1),
        "agent_seconds_max": round(max(secs), 1) if secs else 0,
        "tokens_in": sum(m["in"] for m in main_logs) + sum(a["in"] for a in agents),
        "tokens_out_main": main_out,
        "tokens_out_subagents": sub_out,
        "tool_calls": sum(m["tool_calls"] for m in main_logs) + sum(a["tool_calls"] for a in agents),
        "wall_seconds": round(wall, 1) if wall else None,
        "out_tokens_per_wall_sec": round((main_out + sub_out) / wall, 2) if wall else None,
        "commits": commits(runs / name),
    })
    return res


def main(argv):
    args = [a for a in argv if a != "--json"]
    if len(args) < 2:
        print("usage: fanout.py RUNS_DIR NAME... [--json]", file=sys.stderr)
        return 2
    rows = [summarize(args[0], n) for n in args[1:]]
    if "--json" in argv:
        print(json.dumps(rows, indent=2))
        return 0
    fmt = "%-22s %-5s %-5s %-9s %-9s %-9s %-8s %-7s %s"
    print(fmt % ("ARM", "SUBS", "PEAK", "SUB-SECS", "OUT-MAIN", "OUT-SUBS", "TOK/S", "COMMITS", "TYPES"))
    for r in rows:
        if not r["found"]:
            print("%-22s no session logs at %s/%s.session" % (r["arm"], args[0], r["arm"]))
            continue
        types = ",".join(f"{k}x{v}" for k, v in sorted(r["by_type"].items())) or "-"
        print(fmt % (r["arm"], r["subagents"], r["peak_concurrency"], r["agent_seconds_total"], r["tokens_out_main"],
                     r["tokens_out_subagents"], r["out_tokens_per_wall_sec"] if r["out_tokens_per_wall_sec"] is not None else "-",
                     r["commits"] if r["commits"] is not None else "-", types))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
