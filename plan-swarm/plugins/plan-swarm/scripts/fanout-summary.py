#!/usr/bin/env python3
"""Summarize plan-swarm fan-out for one A/B arm.

usage: fanout-summary.py LOG_DIR [--repo PATH] [--branch swarm/0042] [--json]

Reads LOG_DIR/subagents.jsonl (written by fanout-log.py) and, optionally, the
git history of the integration branch. Prints subagent count, peak concurrency,
durations, tokens (from transcripts, when readable) and git-side counts.
"""
import argparse, json, os, subprocess, sys
from datetime import datetime


def load(path):
    out = []
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except Exception:
                    pass
    return out


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def transcript_stats(path):
    """first/last timestamp and summed token usage from a transcript jsonl."""
    stats = {"first": None, "last": None, "in": 0, "out": 0,
             "cache_read": 0, "cache_write": 0, "tool_calls": 0}
    if not path or not os.path.exists(path):
        return stats
    for line in open(path):
        try:
            e = json.loads(line)
        except Exception:
            continue
        t = parse_ts(e.get("timestamp", "")) if e.get("timestamp") else None
        if t:
            stats["first"] = t if stats["first"] is None else min(stats["first"], t)
            stats["last"] = t if stats["last"] is None else max(stats["last"], t)
        msg = e.get("message") or {}
        u = msg.get("usage") or {}
        stats["in"] += u.get("input_tokens", 0) or 0
        stats["out"] += u.get("output_tokens", 0) or 0
        stats["cache_read"] += u.get("cache_read_input_tokens", 0) or 0
        stats["cache_write"] += u.get("cache_creation_input_tokens", 0) or 0
        c = msg.get("content")
        if isinstance(c, list):
            stats["tool_calls"] += sum(1 for b in c if isinstance(b, dict) and b.get("type") == "tool_use")
    return stats


def build_agents(events):
    starts = {}
    agents = []
    for e in events:
        key = e.get("agent_id") or None
        if e["event"] == "SubagentStart":
            starts[key or f"anon{len(starts)}"] = e
        elif e["event"] == "SubagentStop":
            s = starts.pop(key, None) if key else None
            tp = e.get("agent_transcript_path") or e.get("transcript_path")
            st = transcript_stats(tp)
            start_ts = s["ts"] if s else st["first"]  # fall back to transcript
            agents.append({
                "agent_id": key, "agent_type": e.get("agent_type") or (s or {}).get("agent_type", ""),
                "start": start_ts, "end": e["ts"],
                "seconds": (e["ts"] - start_ts) if start_ts else None,
                "tokens_in": st["in"], "tokens_out": st["out"],
                "cache_read": st["cache_read"], "tool_calls": st["tool_calls"],
                "transcript": tp,
            })
    return agents, list(starts.values())  # second: started, never stopped


def peak_concurrency(agents):
    pts = []
    for a in agents:
        if a["start"]:
            pts += [(a["start"], 1), (a["end"], -1)]
    cur = peak = 0
    for _, d in sorted(pts, key=lambda p: (p[0], p[1])):
        cur += d
        peak = max(peak, cur)
    return peak


def git_counts(repo, branch):
    def run(*a):
        return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True).stdout
    base = run("merge-base", branch, "HEAD").strip() or None
    rng = f"{base}..{branch}" if base else branch
    log = run("log", "--format=%H%x1f%s%x1f%b%x1e", rng).split("\x1e")
    commits = [c.strip().split("\x1f") for c in log if c.strip()]
    merges = len(run("log", "--merges", "--format=%H", rng).split())
    verified = sum(1 for c in commits if len(c) > 2 and "Verified:" in c[2])
    return {"commits": len(commits), "merge_commits": merges, "verified_commits": verified}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log_dir")
    ap.add_argument("--repo")
    ap.add_argument("--branch")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    events = load(os.path.join(a.log_dir, "subagents.jsonl"))
    agents, unfinished = build_agents(events)
    secs = [x["seconds"] for x in agents if x["seconds"]]
    res = {
        "arm": next((e["arm"] for e in events if e.get("arm")), ""),
        "run_id": next((e["run_id"] for e in events if e.get("run_id")), ""),
        "subagents": len(agents),
        "unfinished": len(unfinished),
        "peak_concurrency": peak_concurrency(agents),
        "total_agent_seconds": round(sum(secs), 1),
        "max_agent_seconds": round(max(secs), 1) if secs else 0,
        "tokens_in": sum(x["tokens_in"] for x in agents),
        "tokens_out": sum(x["tokens_out"] for x in agents),
        "cache_read": sum(x["cache_read"] for x in agents),
        "tool_calls": sum(x["tool_calls"] for x in agents),
    }
    if a.repo and a.branch:
        res["git"] = git_counts(a.repo, a.branch)
        res["git_vs_hook_gap"] = res["git"]["verified_commits"] - res["subagents"]
    if a.json:
        print(json.dumps({"summary": res, "agents": agents}, indent=2))
    else:
        for k, v in res.items():
            print(f"{k:22} {v}")


if __name__ == "__main__":
    sys.exit(main())
