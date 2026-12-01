---
status: active
date: 2026-11-26
specs: [specs/csv-export/spec.md]
adr: [adr/0010-csv-export-format.md]
---

# CSV Export Implementation Plan

> **Training example.** This is a made-up plan, written in the `docs/plans/` format (see `planning-docs-plans.md`)
> so the [plan-swarm how-to](../how-to-run-plan-swarm.md) has something to point at. Every file, number and
> test in it is invented. A real plan lives at `docs/plans/0042-csv-export.md`, with its section in
> `docs/plans/TODO.md`.

## Goal

Add a `report export --format csv` command that writes the monthly report as a CSV file, with tests, an ADR for
the format choice, and a how-to for operators.

## Context

- The report already exists as `src/report.py`; there is no export path.
- Phase 0 is a decision only the owner can make (which CSV dialect). Everything after it is blocked until it is ticked.
- plan-swarm reads each task's `depends_on`, `owns` and `verify` to build its waves. A task with no runnable
  verify command is not dispatched.

## Tasks

### Phase 0: decision (owner)

- [ ] 0042.1 Decide the CSV dialect (comma or semicolon, quoting, header row) and record it in the plan
  - owner: you · verify: none (a decision) · **not dispatched**

### Phase 1: tests first

- [ ] 0042.2 Write routing tests: `report export` is reachable and rejects unknown formats
  - depends_on: 0042.1 · owns: `tests/test_routing.py`
  - verify: `pytest tests/test_routing.py`
- [ ] 0042.3 Write exporter tests (expected to fail until 0042.5 exists)
  - depends_on: 0042.1 · owns: `tests/test_export.py`
  - verify: `pytest tests/test_export.py` (xfail count only)

### Phase 2: the exporter and its docs

- [ ] 0042.4 Write ADR 0010, the CSV format decision
  - depends_on: Phase 1 (0042.2, 0042.3) · owns: `docs/adr/0010-csv-export-format.md`
  - verify: docs format and link check (generic; the owner accepts it)
- [ ] 0042.5 Implement `src/export.py` so the exporter tests pass
  - depends_on: 0042.3 (and Phase 1 as a whole) · owns: `src/export.py`, `tests/test_export.py` (this wave only)
  - verify: `pytest tests/test_export.py` then `pytest -q`
- [ ] 0042.6 Write the operator how-to
  - depends_on: Phase 1 (0042.2, 0042.3) · owns: `docs/process/export.md`
  - verify: docs format and link check (generic; the owner accepts it)

### Phase 3: wiring and live check

- [ ] 0042.7 Wire `export` into the CLI and declare the module in the build file
  - depends_on: 0042.5 · owns: `src/cli.py`, `pyproject.toml`
  - verify: `pytest -q`
  - note: the packaging test fails if `cli.py` imports a module `pyproject.toml` omits, so both change in this one task
- [ ] 0042.8 Run the export against the staging system and compare one report by eye
  - owner: you · verify: your observation · **not dispatched** (a live check)

### Phase 4: close-out

- [ ] 0042.9 Close out the plan: `plan-bash 0042`
  - owner: you · **not dispatched** (`plan-bash` archives the plan)

## Notes

- Expected plan-swarm run: 6 dispatchable tasks in 3 waves (0042.2 and 0042.3; 0042.4, 0042.5 and 0042.6; 0042.7).
  `tests/test_export.py` is touched by 0042.3, 0042.5 and 0042.7, so one task owns it per wave.
- Waves come from `depends_on` plus phase order: a later phase waits for the whole earlier phase unless the plan says
  otherwise. A task that names only 0042.1 would be ready in wave 1, so Phase 2 tasks name Phase 1 here.
- Where a brief is silent a worker records the reading it chose here, under `Notes`, for the owner to confirm.

## Open questions

- Should an empty report write a header-only file or fail? (Recommend: header-only file.) The how-to mock shows
  a worker choosing this where the brief was silent.
