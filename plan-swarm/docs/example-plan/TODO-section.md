# TODO.md section for the example plan

In a real repo this block lives in `docs/plans/TODO.md`. It mirrors the plan file **task for task**: one checkbox
line per task, in the plan's order, no phase roll-ups and no prose (`planning-plan-sync.md`). plan-swarm compares
the two before it starts and stops if the open and done counts differ.

## 0042 CSV export

- [ ] 0042.1 Decide the CSV dialect (owner)
- [ ] 0042.2 Write routing tests
- [ ] 0042.3 Write exporter tests
- [ ] 0042.4 Write ADR 0010, the CSV format decision
- [ ] 0042.5 Implement `src/export.py`
- [ ] 0042.6 Write the operator how-to
- [ ] 0042.7 Wire `export` into the CLI and the build file
- [ ] 0042.8 Run the export against staging (owner, live check)
- [ ] 0042.9 Close out the plan: `plan-bash 0042` (owner)

Counts: 9 open, 0 done. The same as the plan file, which is what the first screen in the how-to shows.
