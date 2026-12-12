# Shared by solver.zsh and ab-docker/run-ab.zsh (source it; do not run it). The generic sandbox pieces: image selection, auth,
# export of a ref, interactive and headless launch, and the step log. Nothing in here knows about A/B pairing or reviews.
# Callers set `set -euo pipefail` and define their own `usage`.

# Environment variables are named SOLVER_<X>. The older AB_<X> names are kept as aliases indefinitely (ADR 0001); new code uses SOLVER_<X>. Each pair is read once, here:
# SOLVER_<X> wins when both are set and differ (a note goes to stderr). Afterwards both names are set and exported, so the code
# below uses SOLVER_*, ab-docker scripts that source this file still read AB_*, and the container gets both (see launch).
for _v in DOCS IMAGE EXPERIMENTS_DIR RUNS_DIR EFFORT AGENTS_FILE ENV_FILE LOGIN ALLOW_DOMAINS SEED_CHECK FIX_TIMEOUT FIX_BUDGET_USD SOLVE_TIMEOUT SOLVE_BUDGET_USD; do
  _n="SOLVER_$_v" _a="AB_$_v"
  if [[ -n "${(P)_n:-}" ]]; then
    [[ -z "${(P)_a:-}" || "${(P)_a}" == "${(P)_n}" ]] || print -u2 -- "solver: $_n and $_a are both set and differ; using $_n"
    export "$_a=${(P)_n}"
  elif [[ -n "${(P)_a:-}" ]]; then
    export "$_n=${(P)_a}"
  fi
done
unset _v _n _a

SOLVER_DIR="${${(%):-%x}:A:h}"
REPO_ROOT="${SOLVER_DIR:h:h}"
# SOLVER_DOCS=1 builds and uses the image with the docs/ harness (planning rules); it is a separate image tag.
# `solve` always runs on the docs image: the solver must follow the docs/ planning rules (plan and TODO sync, commits).
[[ "${1:-}" == solve ]] && export SOLVER_DOCS=1 AB_DOCS=1
if [[ "${SOLVER_DOCS:-0}" == 1 ]]; then IMAGE="${SOLVER_IMAGE:-ab-claude-docs}"; else IMAGE="${SOLVER_IMAGE:-ab-claude}"; fi
EXP_DIR="${SOLVER_EXPERIMENTS_DIR:-$HOME/experiments}"
RUNS_DIR="${SOLVER_RUNS_DIR:-$EXP_DIR/runs}"

die() { print -u2 -- "run-ab: $*"; exit 1 }

# SOLVER_EFFORT (low|medium|high|xhigh|max) is passed to every Claude Code session as --effort, so both arms of a comparison run at
# the same effort. Unset, each model uses its own default, which can differ between models. The value is logged in steps.csv.
typeset -a effort_args; effort_args=()
if [[ -n "${SOLVER_EFFORT:-}" ]]; then
  [[ "$SOLVER_EFFORT" =~ '^(low|medium|high|xhigh|max)$' ]] || die "SOLVER_EFFORT must be low, medium, high, xhigh or max (got '$SOLVER_EFFORT')"
  effort_args=(--effort "$SOLVER_EFFORT")
fi

# SOLVER_AGENTS_FILE=<file> defines subagents for every session of that run (claude --agents). The file holds a JSON object of agents
# ({"name": {"description", "prompt", "model", ...}}) and is passed as a string, so it works for interactive and headless sessions.
# Unset, nothing is added, so an arm that must not delegate never sees an agent. The file's name is logged in steps.csv.
typeset -a agent_args; agent_args=()
if [[ -n "${SOLVER_AGENTS_FILE:-}" ]]; then
  [[ -f "$SOLVER_AGENTS_FILE" ]] || die "SOLVER_AGENTS_FILE=$SOLVER_AGENTS_FILE not found"
  python3 -I -c 'import json, sys; d = json.load(open(sys.argv[1])); sys.exit(0 if isinstance(d, dict) and d else 1)' "$SOLVER_AGENTS_FILE" 2>/dev/null \
    || die "SOLVER_AGENTS_FILE=$SOLVER_AGENTS_FILE must hold a non-empty JSON object of agents"
  agent_args=(--agents "$(<"$SOLVER_AGENTS_FILE")")
fi
# ";agents=<file name>" for the step log's detail column when SOLVER_AGENTS_FILE is set, nothing otherwise (older readers see no change).
agents_detail() { [[ -n "${SOLVER_AGENTS_FILE:-}" ]] && print -rn -- ";agents=${SOLVER_AGENTS_FILE:t}"; return 0 }

now_utc() { date -u +%FT%TZ }

# Appends one row to <run>.reviews/steps.csv (outside the run folder, so the arm cannot touch it). The cost dashboard joins
# these rows to the session logs in <run>.session by time. Columns: start,end,type,round,model,commit,detail
# type: arm (interactive run), resume (interactive resume), fix (headless fix session), review (written by review-round.zsh),
#       solve (headless solve)
# detail: ;-separated key=value pairs, no commas.
log_step() {  # name type round model dir detail start
  local logdir="$RUNS_DIR/$1.reviews" commit
  commit=$(git -C "$5" rev-parse --short HEAD 2>/dev/null || true)
  mkdir -p "$logdir"
  [[ -f "$logdir/steps.csv" ]] || print "start,end,type,round,model,commit,detail" > "$logdir/steps.csv"
  print -r -- "$7,$(now_utc),$2,$3,$4,$commit,$6" >> "$logdir/steps.csv"
}

# Reads ANTHROPIC_API_KEY from the env file when it is not already in the environment. The file is parsed, not sourced,
# so nothing else in it can run, and it must not be readable by other users.
load_env_key() {
  [[ -z "${ANTHROPIC_API_KEY:-}" ]] || return 0
  local f="${SOLVER_ENV_FILE:-$EXP_DIR/.env}" line mode
  [[ -f "$f" ]] || return 0
  mode=$(stat -c %a "$f" 2>/dev/null || stat -f %Lp "$f")
  [[ "$mode" == 600 || "$mode" == 400 ]] || die "$f is readable by others (mode $mode); run: chmod 600 $f"
  line=$(grep -E '^[[:space:]]*(export[[:space:]]+)?ANTHROPIC_API_KEY=' "$f" | tail -1) || true
  [[ -n "$line" ]] || return 0
  line="${line#*=}"; line="${line%\"}"; line="${line#\"}"; line="${line%\'}"; line="${line#\'}"
  [[ -n "$line" ]] || return 0
  export ANTHROPIC_API_KEY="$line"
}

# Sets the global auth_args array: an API key (default), or SOLVER_LOGIN=1 to sign in inside the container (/login) with a
# Claude account, e.g. a Pro, Max or Enterprise plan. Login needs claude.ai and platform.claude.com reachable, so they join the firewall allowlist.
typeset -a auth_args
endpoint_hostport=""
# SOLVER_BASE_URL=http://<host>:<port> points Claude Code at a self-hosted endpoint that speaks the Anthropic Messages API (Ollama 0.14+,
# llama.cpp's llama-server) instead of api.anthropic.com. No Anthropic key is needed or passed (the container gets an empty
# ANTHROPIC_API_KEY, so a key exported on the host never reaches it), requests go to your server, and the firewall opens exactly that one
# host:port. SOLVER_AUTH_TOKEN (default "ollama") is the placeholder token; SOLVER_TIER_MODEL=<name> maps Claude Code's opus/sonnet/haiku
# tiers to that local model name for its background calls (check that your Claude Code version honours these variables).
# api.anthropic.com stays on the allowlist, so a stray call is not blocked, but no key goes with it.
endpoint_setup() {
  local url="$SOLVER_BASE_URL" rest host port
  [[ "$url" == http://* || "$url" == https://* ]] || die "SOLVER_BASE_URL must start with http:// or https:// (got '$url')"
  [[ "${SOLVER_LOGIN:-0}" != 1 ]] || die "SOLVER_BASE_URL and SOLVER_LOGIN=1 cannot be combined"
  rest="${url#*://}"; rest="${rest%%/*}"
  host="${rest%%:*}"; port="${rest#*:}"; [[ "$port" == "$rest" ]] && port=""
  [[ -n "$port" ]] || { [[ "$url" == https://* ]] && port=443 || port=80 }
  [[ "$host" =~ '^[A-Za-z0-9._-]+$' ]] || die "SOLVER_BASE_URL host must be a name or IPv4 address (got '$host')"
  [[ "$port" =~ '^[0-9]+$' ]] || die "SOLVER_BASE_URL port must be a number (got '$port')"
  endpoint_hostport="$host:$port"
  auth_args=(-e "ANTHROPIC_BASE_URL=$url" -e "ANTHROPIC_AUTH_TOKEN=${SOLVER_AUTH_TOKEN:-ollama}" -e "ANTHROPIC_API_KEY=" -e "SOLVER_ALLOW_ENDPOINTS=$endpoint_hostport")
  [[ "$host" != host.docker.internal ]] || auth_args+=(--add-host=host.docker.internal:host-gateway)
  if [[ -n "${SOLVER_TIER_MODEL:-}" ]]; then
    auth_args+=(-e "ANTHROPIC_DEFAULT_OPUS_MODEL=$SOLVER_TIER_MODEL" -e "ANTHROPIC_DEFAULT_SONNET_MODEL=$SOLVER_TIER_MODEL" -e "ANTHROPIC_DEFAULT_HAIKU_MODEL=$SOLVER_TIER_MODEL")
  fi
}
# ";endpoint=<host:port>" for the step log's detail column when the arm runs on a self-hosted endpoint, nothing otherwise.
endpoint_detail() { [[ -n "${SOLVER_BASE_URL:-}" && -n "$endpoint_hostport" ]] && print -rn -- ";endpoint=$endpoint_hostport"; return 0 }

auth_setup() {
  auth_args=(); endpoint_hostport=""
  local allow="api.anthropic.com ${SOLVER_ALLOW_DOMAINS:-}"   # SOLVER_ALLOW_DOMAINS adds to the API host, never replaces it
  if [[ -n "${SOLVER_BASE_URL:-}" ]]; then
    endpoint_setup
  elif [[ "${SOLVER_LOGIN:-0}" == 1 ]]; then
    allow="$allow claude.ai platform.claude.com"
    print "SOLVER_LOGIN=1 (or AB_LOGIN=1): not passing ANTHROPIC_API_KEY; run /login inside the session. claude.ai and platform.claude.com are allowed through the firewall."
  else
    load_env_key
    [[ -n "${ANTHROPIC_API_KEY:-}" ]] || die "ANTHROPIC_API_KEY is not set and not in ${SOLVER_ENV_FILE:-$EXP_DIR/.env} (or use SOLVER_LOGIN=1 to sign in with an account)"
    auth_args=(-e ANTHROPIC_API_KEY)
  fi
  auth_args+=(-e "SOLVER_ALLOW_DOMAINS=${allow% }" -e "AB_ALLOW_DOMAINS=${allow% }")
}

launch() {  # name model dir   (uses auth_args)
  local sess="$RUNS_DIR/$1.session"; mkdir -p "$sess"
  docker run --rm -it --name "ab-$1" \
    --cap-add NET_ADMIN \
    "${auth_args[@]}" \
    -e "SOLVER_NAME=$1" -e "AB_NAME=$1" \
    -v "$3:/work" \
    -v "$sess:/home/claude/.claude/projects" \
    "$IMAGE" claude --model "$2" "${effort_args[@]}" "${agent_args[@]}"
}

# Validates a new run and exports <ref> of <src> to $RUNS_DIR/<name> (no .git, no history). Sets the global `dir`.
prepare_run() {  # name src ref   (calls auth_setup)
  local name="$1" src="$2" ref="$3"
  [[ "$name" =~ '^[a-z0-9]+(-[a-z0-9]+)*$' ]] || die "name must be lowercase letters, digits and hyphens (got '$name')"
  auth_setup
  git -C "$src" rev-parse --git-dir >/dev/null 2>&1 || die "$src is not a git repository"
  git -C "$src" rev-parse --verify --quiet "$ref^{commit}" >/dev/null || die "ref '$ref' not found in $src"
  docker image inspect "$IMAGE" >/dev/null 2>&1 || die "image '$IMAGE' not built; run: run-ab.zsh build"

  local srcreal runreal
  srcreal="${src:A}"
  dir="$RUNS_DIR/$name"
  mkdir -p "$RUNS_DIR"
  runreal="${RUNS_DIR:A}"
  [[ "$runreal/" != "$srcreal/"* ]] || die "runs folder ($runreal) is inside the source repo; set SOLVER_RUNS_DIR elsewhere"
  [[ ! -e "$dir" ]] || die "$dir already exists; remove it or pick another name (never reuse a run)"
  local stale; for stale in "$dir.session" "$dir.reviews"; do
    [[ ! -e "$stale" ]] || die "$stale is left over from an earlier run of this name; remove it first (it would mix two runs' logs)"
  done

  # Optional leak check: SOLVER_SEED_CHECK=<script> is run as `zsh <script> <src> <ref>` and must exit 0 before anything is exported.
  if [[ -n "${SOLVER_SEED_CHECK:-}" ]]; then
    [[ -f "$SOLVER_SEED_CHECK" ]] || die "SOLVER_SEED_CHECK=$SOLVER_SEED_CHECK not found"
    zsh "$SOLVER_SEED_CHECK" "$src" "$ref" || die "seed leak check failed for $src @ $ref; nothing exported"
  fi

  # Export the files at <ref> only: no .git, no other branches, no history.
  mkdir -p "$dir"
  git -C "$src" archive "$ref" | tar -x -C "$dir"
  print "exported $(git -C "$src" rev-parse --short "$ref") to $dir (only this folder is mounted)"
}

# `timeout` is GNU coreutils; macOS has neither `timeout` nor `gtimeout` unless coreutils is installed (sudo port install coreutils).
# Use whichever exists, else perl's alarm (ships with macOS). Exit status 124 means timed out in every case.
run_with_timeout() {  # seconds command...
  local secs="$1"; shift
  if command -v timeout >/dev/null 2>&1; then timeout "$secs" "$@"
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$secs" "$@"
  else
    perl -e 'my $s = shift; my $pid = fork(); die "fork: $!" unless defined $pid;
      if (!$pid) { exec @ARGV or exit 127 }
      local $SIG{ALRM} = sub { kill "TERM", $pid; waitpid($pid, 0); exit 124 };
      alarm $s; waitpid($pid, 0); exit($? >> 8)' "$secs" "$@"
  fi
}

# One non-interactive Claude Code turn in the arm's container (no TTY, nothing to answer). Same image, mount and firewall
# as `run`. --dangerously-skip-permissions only skips permission prompts: the container is the sandbox, and git-guard and
# auto-mode are hooks, so they still apply. SOLVER_FIX_TIMEOUT (seconds) and SOLVER_FIX_BUDGET_USD bound one fix session.
launch_headless() {  # name model dir prompt   (uses auth_args)
  local name="$1" model="$2" dir="$3" prompt="$4" rc=0 sess="$RUNS_DIR/$1.session"
  local secs="${5:-${SOLVER_FIX_TIMEOUT:-1200}}" budget="${6:-${SOLVER_FIX_BUDGET_USD:-2}}"   # solve passes its own, larger bounds
  mkdir -p "$sess"
  run_with_timeout "$secs" docker run --rm --name "ab-$name" \
    --cap-add NET_ADMIN \
    "${auth_args[@]}" \
    -e "SOLVER_NAME=$name" -e "AB_NAME=$name" \
    -v "$dir:/work" \
    -v "$sess:/home/claude/.claude/projects" \
    "$IMAGE" claude -p "$prompt" \
      --model "$model" \
      "${effort_args[@]}" \
      "${agent_args[@]}" \
      --dangerously-skip-permissions \
      --max-budget-usd "$budget" || rc=$?
  if (( rc == 124 )); then docker rm -f "ab-$name" >/dev/null 2>&1 || true; print -u2 -- "run-ab: headless session timed out after ${secs}s"; fi
  return $rc
}
