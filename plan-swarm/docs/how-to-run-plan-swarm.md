# How to run plan-swarm on a plan

A training walk-through of one `plan-swarm` run, from the command to the archive. The screens are
**mocked** from a real run (an 11-task plan, five waves, 2026-11-26) on a made-up plan, [0042 CSV
export](example-plan/0042-csv-export.md), so you can follow the process without the project details. Output is shortened; the real
screens carry more noise, but the blocks and the messages are the ones to expect.

## What plan-swarm does

It runs the open tasks of a numbered plan under `docs/plans/` as **waves** of subagents, in
dependency order. One session plays two roles:

| Role | Who | Does | Never does |
|---|---|---|---|
| Coordinator | Your Claude session | Reads the plan, builds the graph, shows it, verifies, merges, ticks the plan | Implements a task |
| Worker | A subagent in its own git worktree | Implements one task in the files it owns, commits with a `Verified:` line | Edits the plan, `TODO.md` or the index; ticks anything |
| Owner | You | Gives the go-ahead, answers decisions, does live steps, decides the merge and the push | |

In short: the coordinator splits the plan into waves of parallel workers, checks each wave itself, and only then
starts the next. Step 2 shows the waves it works out; Steps 3 and 4 repeat per wave.

## The example plan

The screens use a made-up plan, [0042 CSV export](example-plan/0042-csv-export.md), written in the `docs/plans/` format: front matter, phased
tasks with `depends_on`, owned files and verify commands, and a matching `TODO.md` section. Read it alongside the
screens: [`example-plan/0042-csv-export.md`](example-plan/0042-csv-export.md) and its
[`TODO.md` section](example-plan/TODO-section.md). Tasks 0042.1, 0042.8 and 0042.9 are the owner's, which is why the
swarm dispatches six of nine.

## Before you start

- The plan exists as `docs/plans/NNNN-title.md`, and its section in `docs/plans/TODO.md` matches it task for task.
- Every task you want a worker to do has a **runnable verify command** (a test, a check). A task without one is not dispatched.
- The working tree is clean. Decisions only you can make (a "Phase 0") are written in the plan as tasks for you.
- Know the cost: workers run on your session's login and count against its usage limits. No API key.

## Step 1: invoke it and read the resolve summary

![Resolve and read](../images/01-invoke-and-resolve.png)

Run `/plan-swarm 0042`. The coordinator finds exactly one plan, compares it to `TODO.md`, notes the
base ref, and sorts the open tasks into **dispatchable** and **not dispatched**.

Check:

- The plan and `TODO.md` counts are equal. If they are not, it stops. Fix the desync first.
- The not-dispatched list is right: decisions, live steps and the close-out are yours.
- Any ordering it found by reading the code (shared test files, packaging tests) makes sense.

## Step 2: read the waves and give the go-ahead

![Waves, Needs you, bounds and the question](../images/02-waves-and-go-ahead.png)

The waves table is the coordinator's up-front calculation, the same picture as this diagram. Tasks in one wave
run in parallel as workers, one per task; each wave's results fan back in to a verify step, and the next wave starts
only after that. Purple is the coordinator, green a worker, yellow you:

![Slide version: fan out, verify, repeat](../images/09-fan-out-slide.png)

_Source: [`diagrams/fan-out-slide.mmd`](diagrams/fan-out-slide.mmd). Re-render with `zsh docs/diagrams/render.zsh`. The image is 16:9, so it drops straight into a slide deck. The waves are the plan's calculation, not a promise: they are recomputed after each wave, so a failure or a new finding can change them._

This is the only screen where you decide whether to spend. It shows:

- the **waves** table: task, what, the file(s) each worker owns, the verify command. Two tasks in one wave never share a file.
- the **Needs you** checklist: everything that is yours. One reply can answer all of it.
- the **bounds**: task count, workers per wave, one retry per task, the most subagent runs this can reach.

It then asks in plain text and **dispatches nothing** until you reply. A notification or an auto-answer is not a go-ahead.

Reply in your own words, for example: "yes, phase 0 is confirmed, run it". Confirming Phase 0 here lets the coordinator tick it before dispatch.

## Step 3: dispatch a wave

![Workers launched](../images/03-wave-dispatch.png)

The coordinator ticks any task you just confirmed and commits it on an **integration branch**
(`swarm/0042`, cut from the base ref), then starts the wave's workers in one message, each in its own
worktree. A brief is self-contained: the task word for word, the files it owns, the verify command, and
the rules. Workers do not see your conversation.

While they run, nothing needs you. Typical time per task is one to two minutes.

### What you should see while a wave is running

The status area under the input box is the live view. It shows the session's usage line and mode, then
one `general-purpose` row per running worker with its elapsed time and tokens. Wave 2 above has three
rows; a one-task wave has one:

![A one-worker wave running](../images/03b-wave-running.png)

How to read it:

- **One row per worker in the wave.** The count matches "N background agents launched" (never more than `--max-workers`). Rows disappear as workers finish.
- **Elapsed time and tokens climb together.** Roughly a minute and about 100k tokens per task is normal. A row far past `--worker-minutes` (default 20) is stopped and counted as a failure.
- **The coordinator says it will not report results until the notifications arrive.** It does not guess.
- **The usage line (`5h`, `7d`) is your budget.** If it nears the limit, the coordinator stops dispatching and reports.

## Step 4: the coordinator verifies, it does not trust

![Verification report for a wave](../images/04-verify-wave-report.png)

A worker's "done" is a claim. For each task the coordinator merges the worker's branch onto
`swarm/0042`, runs the verify command **itself** and the whole suite, and reads the diff.

Read the report for:

- **claim vs own run**: they should agree. A difference is the point of the check.
- **diffs read**: only owned files changed; nothing in the plan, `TODO.md` or the index.
- **ticked**: the task is checked in the plan and `TODO.md` together, one commit each, counts still equal.
- **readings chosen**: where the brief was silent, a worker picked an interpretation. Each one is a **decision waiting for you**. They are not agreed until you say so.

**No prompt is expected here.** The Step 2 go-ahead covers every wave, so the report ends by saying the next wave is
being dispatched, the input box stays empty, and the footer is idle until the next workers start. The readings wait
for the final report. (The real run asked "Shall I run wave 3?" here and waited for a typed yes; see the last section.)

A failed task is retried once with the failure output added. Failing again, it stays unticked, its
dependents are marked blocked, and unrelated tasks keep going. A failed phase gate stops the swarm.

## Step 5: when verification finds something new

![A finding becomes a task](../images/05-finding-becomes-a-task.png)

Sometimes checking a wave shows a design point the plan did not cover (here, an indirect import the
test could not see). The coordinator:

1. reports it with a recommendation;
2. does **not** fix it and does **not** decide it for you;
3. on your yes, adds it to the plan and `TODO.md` first, then dispatches a worker for it.

The plan stays the source of truth, and anything outside the approved plan needs a new go-ahead.

## Step 6: the final report

![Final report](../images/06-final-report.png)

When no task is ready, the coordinator reports each task's status and commit, the full suite result,
the integration branch name, and a closing **Needs you** list: the worker readings to confirm, the
merge go-ahead, the live check, and `plan-bash`.

It proposes the merge; it does not merge into a protected branch or push without your go-ahead. Merge
`swarm/0042` with `--no-ff` so each task stays visible as its own merge commit.

## Step 7: live check, then close the plan

Do the live steps yourself (they are the tasks it left out) and report what you saw. Be exact: the
record says which results are your observation and which a log corroborates.

Then run `/plan-bash 0042`:

![plan-bash report before archiving](../images/07-plan-bash-report.png)

plan-bash reports **before** it changes anything: it classifies each task against the code, the tests
and live state, lists the links an archive would break, and asks. Archiving moves the plan to
`docs/plans/archive/` with the same number. It is a separate action from the swarm.

## Commits and git-guard

git-guard stays on for the whole run: its branch-name check, its sanctioned commit and push paths, and its
allowlist. Inside the **approved plan**, the run commits on its own, in a fixed grouping, without asking again for
each commit. Everything that leaves the approved plan still needs you.

**What is committed on its own, and by whom** (one unit per verified task, never one big commit):

| Commit | Made by | When |
|---|---|---|
| The task's change, with a `Verified:` line | The worker, in its own worktree | When the task is done |
| A merge commit for the task | The coordinator, on the integration branch | After the worker's report |
| The plan and `TODO.md` tick for the task | The coordinator | Only after its own verify run passed |
| A record of the wave (the investigation or run notes) | The coordinator | After each wave |

**What still needs you:** a merge into a protected branch, any push, any task outside the approved plan (a raised cap,
an added task, one you left out), and commits that are not part of the run. In a repo with `develop` and a protected
`main` the merge is a pull request, and the push goes through the `git-push` skill. The integration branch name also
has to pass git-guard's branch-name check (`swarm/0042` only works in a single-branch repo, which is exempt).

### The real run, in numbers

Plan 0007 landed 38 commits on the Mattermost repo (`f1209b3..798d2b3`). Counted from the git log:

| Kind | Count | Confirmed each time? |
|---|---|---|
| Worker commits, one per task | 8 | No: inside the approved run |
| Task merges onto `swarm/0007` | 8 | No: inside the approved run |
| Coordinator commits inside the run: Phase 0, 8 plan ticks, 1 added task, 6 wave records | 16 | No: inside the approved run |
| **Made autonomously inside the run** | **32** | Under the owner's go-ahead for each wave |
| Commits outside the run (the plan itself, channel config, the `conftest.py` fix, the live record) | 5 | Yes, an explicit "yes, commit" each |
| Merge of `swarm/0007` into `master` | 1 | Yes, "yes, merge to master" |
| **Needed a separate yes** | **6** | |

32 of 38 commits were made without a separate confirmation. Nothing was pushed until the owner said to: the
three repos (47 commits in all) went out in three separate pushes, none forced, each after the allowlist and
ahead-and-behind checks.

_Counts come from `git log f1209b3..798d2b3` in the Mattermost repo. That the 5 outside commits each followed an
explicit yes is from the run's investigation notes, not re-checked per commit. The notes do not say which mechanism let
the coordinator's in-run commits through git-guard; this section records the policy, so confirm it matches how you
want the go-ahead to read._

## Quick reference: who does what

| Moment | You | Coordinator |
|---|---|---|
| Start | Run `/plan-swarm NNNN` | Resolve, compare with `TODO.md`, find the base ref |
| Plan shown | Read waves, **Needs you**, bounds; reply yes or change something | Dispatch nothing until you reply |
| Wave runs | Wait | Dispatch, wait, verify on the merged branch, tick |
| Surprise | Answer yes or no on a recommendation | Report it, add a task only on your yes |
| End | Confirm readings, decide the merge, run live steps | Report, propose |
| Close | `/plan-bash NNNN` and answer its questions | Report before changing, then archive |

## Common questions

- **Can I stop it?** Yes. Reply in the session; with a rate limit it stops dispatching on its own. A run state file in `.git/plan-swarm/` lets `--resume` continue.
- **See the plan without running it?** `--dry-run` stops after Step 2.
- **How many workers?** `--max-workers` (default 3), `--max-tasks` (default 10), `--worker-minutes` (default 20).
- **A task needs a database, secrets or a model server?** It is a background job the coordinator runs itself, not a worker task, because a worktree does not have them.
- **One `[hard]` task?** Use `auto-mode:solve` instead.

## About the real run behind these screens

The mock follows the skill as written, which asks for the go-ahead once and then runs every wave. The
real run on plan 0007 had you say "yes, run wave N" before each wave. That is not what the skill
asks for (the skill pauses only for a failed
phase gate, a rate limit, the task cap, a worker blocked on something only you can give, or anything
outside the approved plan). Expect either style; the Step 2 reply is the one that matters.

The real record, with the original screenshots, is in the Mattermost repo:
`LosusAIOps/mattermost/docs/investigate/2026-11-26-plan-swarm-run-on-plan-0007/`.

## Related

- [`SKILL.md`](../plugins/plan-swarm/skills/plan-swarm/SKILL.md): the full rules.
- `plan-bash`: archive a finished plan. `auto-mode:solve`: one `[hard]` task.
