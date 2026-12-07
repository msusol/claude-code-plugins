#!/usr/bin/env zsh
# Tests for hooks/fanout-log.py and scripts/fanout-summary.py
set -uo pipefail
HERE="${0:A:h}"
HOOK="$HERE/../plugins/plan-swarm/hooks/fanout-log.py"
SUM="$HERE/../plugins/plan-swarm/scripts/fanout-summary.py"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fail=0
ok() { print "ok   $1"; }
bad() { print "FAIL $1"; fail=1; }

# 1. no SWARM_LOG_DIR -> writes nothing, exits 0
print '{"hook_event_name":"SubagentStart","agent_id":"a0"}' | env -u SWARM_LOG_DIR python3 "$HOOK" \
  && [[ -z "$(ls -A $T)" ]] && ok "unset env is a no-op" || bad "unset env is a no-op"

# 2. bad JSON never fails
print 'not json' | SWARM_LOG_DIR=$T/bad python3 "$HOOK" && ok "bad payload exits 0" || bad "bad payload exits 0"

# 3. three overlapping agents -> count 3, peak 3, tokens summed
export SWARM_LOG_DIR=$T/res ARM=test RUN_ID=r1
for i in 1 2 3; do print "{\"hook_event_name\":\"SubagentStart\",\"agent_id\":\"a$i\"}" | python3 "$HOOK"; done
sleep 1
for i in 1 2 3; do
  print "{\"timestamp\":\"2026-12-06T10:00:0$i.000Z\",\"message\":{\"usage\":{\"input_tokens\":100,\"output_tokens\":50},\"content\":[{\"type\":\"tool_use\"}]}}" > $T/a$i.jsonl
  print "{\"hook_event_name\":\"SubagentStop\",\"agent_id\":\"a$i\",\"agent_transcript_path\":\"$T/a$i.jsonl\"}" | python3 "$HOOK"
done
out=$(python3 "$SUM" "$SWARM_LOG_DIR")
[[ "$out" == *"subagents"*3* ]] && ok "counts 3 subagents" || bad "counts 3 subagents"
[[ "$out" == *"peak_concurrency"*3* ]] && ok "peak concurrency 3" || bad "peak concurrency 3"
[[ "$out" == *"tokens_in"*300* ]] && ok "sums tokens" || bad "sums tokens"

# 4. hooks.json is valid JSON
python3 -c "import json,sys;json.load(open('$HERE/../plugins/plan-swarm/hooks/hooks.json'))" && ok "hooks.json valid" || bad "hooks.json valid"

exit $fail
