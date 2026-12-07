#!/usr/bin/env python3
"""plan-swarm hook: append one JSON line per SubagentStart / SubagentStop.

Opt-in: does nothing unless SWARM_LOG_DIR is set, so normal use is unaffected.
Env (set per A/B arm, e.g. in the container):
  SWARM_LOG_DIR  directory to write subagents.jsonl into (mount it as a volume)
  ARM            arm label, e.g. sonnet-docs-plugin
  RUN_ID         run identifier

Never blocks Claude: always exits 0.
"""
import json, os, sys, time

LOG_DIR = os.environ.get("SWARM_LOG_DIR")
if not LOG_DIR:
    sys.exit(0)

try:
    payload = json.load(sys.stdin)
except Exception:
    payload = {"_parse_error": True}

rec = {
    "ts": time.time(),
    "arm": os.environ.get("ARM", ""),
    "run_id": os.environ.get("RUN_ID", ""),
    "event": payload.get("hook_event_name", ""),
    "session_id": payload.get("session_id", ""),
    "agent_id": payload.get("agent_id", ""),
    "agent_type": payload.get("agent_type", ""),
    "transcript_path": payload.get("transcript_path", ""),
    "agent_transcript_path": payload.get("agent_transcript_path", ""),
    "cwd": payload.get("cwd", ""),
    "raw": payload,  # keep everything; field names vary by Claude Code version
}

try:
    d = LOG_DIR
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "subagents.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
except Exception as e:
    print(f"fanout-log: {e}", file=sys.stderr)

sys.exit(0)
