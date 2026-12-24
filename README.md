# claude-code-plugins

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Author:** Mark Susol

Personal collection of [Claude Code](https://claude.ai/code) plugins.

## Plugins

| Plugin | Version | Description |
|--------|---------|-------------|
| [auto-mode](auto-mode/) | 1.17.1 | Stop hook + `/auto-mode` skill: Claude keeps working through its own recommended next steps (capped) when switched on or on an `exp/*` branch; grants no permissions |
| [bug-bash](bug-bash/) | 1.0.0 | The `/bug-bash` skill: given a ticket key, sweeps `docs/plans/` and `TODO.md` for stale entries tied to that ticket and archives what is done |
| [cost-dashboard](cost-dashboard/) | 0.7.1 | The `/cost-dashboard:dashboard` command: HTML dashboard of estimated Claude Code cost per session, task, model, and subagent from local session logs |
| [db-guard](db-guard/) | 1.0.0 | Two-layer guard against unauthorized `DROP TABLE`, `TRUNCATE`, `DROP DATABASE`, `DROP SCHEMA`, and `DROP COLUMN` |
| [dgx-spark](dgx-spark/) | 1.0.0 | Global `dgx-spark-*` rules for the DGX Spark host: Docker context/daemon gotchas and other host-level facts |
| [docs](docs/) | 1.10.1 | Deploys `planning-*` rules to `~/.claude/rules/` and @-imports them in `~/.claude/CLAUDE.md` — Claude Code-native only |
| [docs-hub](docs-hub/) | 0.8.1 | The `/docs-hub:hub` command: builds a docs hub page (plan progress, decisions, specs, process docs, investigations, open work) from a repo's planning-docs layout, or serves it with live rebuilds |
| [git-guard](git-guard/) | 1.6.0 | Three-layer protection against unauthorized `git commit` and `git push`, plus branch-naming enforcement (GitFlow Lite) |
| [jira-tickets](jira-tickets/) | 1.0.0 | The `/jira-describe` skill: a living Current Status + append-only History layout for Jira ticket descriptions, and which Atlassian tool path renders real Markdown/ADF |
| [kaggle](kaggle/) | 1.1.1 | Light harness for Kaggle competitions: `kaggle-*` rules, a project-scaffold skill, and `/kaggle:new` + `/kaggle:preflight` commands |
| [plan-bash](plan-bash/) | 1.0.0 | The `/plan-bash` skill: given a plan number (`plan-bash 0007`), checks that one numbered plan against live state and archives it with its number intact |
| [plan-swarm](plan-swarm/) | 1.3.1 | The `/plan-swarm` skill: runs the open tasks of one or more numbered plans in parallel waves of subagents, in dependency order |
| [scratch-guard](scratch-guard/) | 1.0.0 | PreToolUse hook that blocks scratch/test scripts from being written as standalone files in a shared system temp directory outside the session scratchpad |
| [screenshot](screenshot/) | 1.0.0 | The `/ss` skill: loads your N latest screenshots into the session, from `~/ScreenShots` or a folder you set |
| [usage-statusline](usage-statusline/) | — | Status line showing model, context %, and subscription rate limits |

## Usage

Clone the repo, then deploy every plugin in one shot:

```zsh
git clone https://github.com/msusol/claude-code-plugins.git
cd claude-code-plugins
./deploy-all.zsh
```

Or deploy just one or a few by name (matching each plugin's top-level directory):

```zsh
./deploy-all.zsh docs
./deploy-all.zsh docs git-guard
```

Or run each plugin's own installer directly:

```zsh
./docs/deploy.zsh
./kaggle/deploy.zsh
./db-guard/deploy.zsh
./git-guard/deploy.zsh
./dgx-spark/deploy.zsh
./jira-tickets/deploy.zsh
./scratch-guard/deploy.zsh
./bug-bash/deploy.zsh
./plan-bash/deploy.zsh
./plan-swarm/deploy.zsh
./docs-hub/deploy.zsh
./cost-dashboard/deploy.zsh
./screenshot/deploy.zsh
./usage-statusline/deploy.zsh
```

All plugins are published under a single marketplace named **`losus-ai`** (defined in the
repo-root `.claude-plugin/marketplace.json`). Each `deploy.zsh` registers that one
marketplace and installs its plugin as `<name>@losus-ai`. You can also add the marketplace
once and install any plugin directly:

```zsh
claude plugin marketplace add msusol/claude-code-plugins
claude plugin install kaggle@losus-ai
claude plugin install docs@losus-ai
claude plugin install git-guard@losus-ai
claude plugin install bug-bash@losus-ai
claude plugin install plan-bash@losus-ai
claude plugin install plan-swarm@losus-ai
claude plugin install docs-hub@losus-ai
claude plugin install cost-dashboard@losus-ai
claude plugin install screenshot@losus-ai
```

(The repo name `claude-code-plugins` is a reserved marketplace name, so the marketplace
is named `losus-ai` instead. Note the marketplace name and the GitHub source path are
independent: `msusol/claude-code-plugins` above is the actual GitHub owner/repo, while
`losus-ai` is just the local marketplace identifier — it's not a real GitHub org.)

All installers (including `deploy-all.zsh` itself) are idempotent — safe to re-run after
pulling updates. To remove a plugin:

```zsh
./docs/uninstall.zsh
./kaggle/uninstall.zsh
./db-guard/uninstall.zsh
./git-guard/uninstall.zsh
./cost-dashboard/uninstall.zsh
./dgx-spark/uninstall.zsh
./scratch-guard/uninstall.zsh
./usage-statusline/uninstall.zsh
```

`jira-tickets`, `bug-bash`, `plan-bash`, `plan-swarm`, `screenshot`, and `docs-hub` have no uninstaller; remove them
with `claude plugin uninstall <name>@losus-ai`.

## Numbered plans, `bug-bash`, and `plan-bash`

The `docs` plugin's rules name new plans `docs/plans/NNNN-title.md` (four digits, per repo, never
reused) and give plans and specs `status` and `date` front matter. Two skills clean up finished work:

| You have | Use |
|---|---|
| A plan number (`0007`) | `plan-bash 0007` |
| A ticket key (`PROJ-1234`) | `bug-bash PROJ-1234` |

Both check the work against live state, report, and ask before moving anything to `docs/plans/archive/`.
Their procedures live in the `docs` plugin's rules, so install `docs` alongside them.

## Plugin design: rules vs rules + hook

Some plugins use only a rule file; others add a PreToolUse hook on top. The distinction is whether there is a runtime event worth intercepting.

**docs — rule only, no hook**

The `docs` plugin is pure context injection. Rules are loaded into the model's context at session start via `@-imports` in `~/.claude/CLAUDE.md`, pointing at files installed under `~/.claude/rules/`. There is no tool call to intercept — the rules are already present before any tool fires. A hook would have nothing to gate on; the rule file *is* the enforcement mechanism. Claude Code-native only — this plugin does not support Cline.

**db-guard — rule + PreToolUse hook**

Db-guard needs two layers because there are two distinct threat surfaces:

- SQL visible in the Bash command string (e.g. `psql -c "DROP TABLE ..."`) — caught by the hook at tool-use time, before execution.
- SQL inside Python scripts where the SQL is not in the command string — caught by the rule file, which defines the investigation-first workflow as a cognitive constraint.

The hook blocks the first class; the rule handles the second. Neither layer covers both cases alone.

**git-guard — rule + PreToolUse hook**

Git-guard needs both layers for the same reason:

- Specific, interceptable Bash events — `git commit`, `git push`, `git tag`, and `git checkout -b` / `git switch -c` / `git branch <name>` — caught by the PreToolUse hook at tool-use time, before execution.
- Reasoning failures — picking the wrong workflow, wrong branch source, or a non-conforming name without a hard block in front of it — addressed by the rule file, `git-guard/src/rules/git-branch-naming.md`, which documents the GitFlow (Lite) convention so Claude follows it proactively instead of only getting blocked reactively.

The pattern is: if the risk is a specific runtime Bash event, add a hook. If the risk is a reasoning failure (wrong workflow, wrong sequence, missing verification), a rule is sufficient. If both apply, use both — the hook is the floor, the rule is what keeps Claude from hitting it in the first place.

## Versioning

Each plugin's `version` is in `<plugin>/plugins/<plugin>/.claude-plugin/plugin.json`, and every push
that changes a plugin must raise it (Claude Code uses the version to find updates). Commits can roll
up: bump once, in the last commit before the push. The Version column in the table above must match each
`plugin.json` (a plugin's README, LICENSE and images do not ship and need no bump). `scripts/check-plugin-versions.zsh`
checks both and `scripts/check-plugin-versions.zsh bump <plugin> patch|minor|major` applies a bump and updates the table; the `git-push` skill
runs the check before each push. See `CLAUDE.md`.

## Known Behaviors

### Auto-memory + commit rule interaction

When testing these plugins in a project that has the `docs` plugin's global planning
rules active (especially `planning-commit-description.md`), you may see Claude
spontaneously say something like "save a memory about the db-guard pattern and commit."
This is not the plugin acting — it is two Claude Code behaviors colliding:

1. **Auto-memory** — Claude Code's built-in memory system writes `.md` files to
   `~/.claude/projects/.../memory/` when it encounters something it considers significant
   (such as a newly installed guard pattern or a schema it just inspected).
2. **Commit rule** — if `planning-commit-description.md` is active, Claude sees the new
   memory files as uncommitted changes and offers to commit them.

Neither behavior originates from the plugin itself. If this is unwanted, the commit
commit rule can be scoped to exclude the memory directory, or the auto-memory system can
be ignored for memory-file changes.

The auto-saved memory is often genuinely useful — Claude captures the *why* behind the
installation (the specific incident that prompted it, the project context, FK counts,
schema state) alongside the *how* (layers, sentinel, workflow). This project-scoped
memory then informs future sessions without needing to re-explain the setup.

Example auto-generated memory from a real db-guard install session
(`~/.claude/projects/<project>/memory/project_db_guard_installed.md`):

```markdown
---
name: project-db-guard-installed
description: db-guard plugin installed globally — protects against DROP TABLE/TRUNCATE/DROP SCHEMA with investigation-first workflow and DB_GUARD_SANCTIONED=1 sentinel
metadata:
  type: project
  originSessionId: 3f806397-a450-4e5a-8b3e-d1e25b29370d
---

db-guard plugin installed 2026-06-13. Mirrors git-guard pattern.

**Why:** User requested protection against accidental table drops (triggered by the
public.parcels issue where migration 060 was never applied and we nearly proposed
dropping a table with 8 FK references).

**Layers:**
- PreToolUse hook: `~/.claude/scripts/db-guard-hook.zsh`
- Rule: `~/.claude/rules/dbguard-destructive-ops.md` — cognitive enforcement for Python-driven SQL
     (installed by db-guard/deploy.zsh; see db-guard/src/rules/dbguard-destructive-ops.md)
- Skill: `/db-drop` — the sanctioned investigation-first path

**Bypass sentinel:** `DB_GUARD_SANCTIONED=1 psql ... "DROP TABLE ..."` — required even
after verbal confirmation.

**Sanctioned workflow:** count rows → schema/FK audit → recovery check → present
findings → explicit confirm → execute with sentinel.
```
