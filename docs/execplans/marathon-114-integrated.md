# Carry standard stream handling into custody (#70, roadmap 4.2.1)

## Purpose and bounds

PR114 at 44adc543 targets main. Its original base predates the PR103 merge
089e7954. Resolve this prerequisite for the participating writer programme
without importing the combined cleaner or changing the neutral handoff. Retain
ADR 001 A1 and the current #70 and Buildlimits #138 contract. This work does
not select a consumer, certify mixed versions or authorize rollout.

## Progress and method

- [x] EP-L1. Fetch both branches. The merge rehearsal conflicts in the
  launcher and repository layout. Compare with the reviewed PR136 combination
  at bfc7b28f. Its argument, stream, refusal and workload modules agree with
  the automatic merge. Record the plan before editing the launcher.
- [ ] EP-L2. Merge main without rewriting the original work. Adopt the
  combined launcher only, and retain both layout descriptions. Check descriptor
  filling precedes dependency construction, and that unit printing retains
  binary paths. Use existing helpers and keep version negotiation, readiness,
  descriptor lifetime and fallback policy unchanged.
- [ ] EP-L3. Run the printing, launcher and custody tests. In a private copy
  remove initial filling and require the missing standard descriptor case to
  detect it between passing runs. Confirm custody refusal still prevents
  workload start. Run make check-fmt, typecheck, lint, test, audit,
  markdownlint and nixie in order. Record the exact tree, hosted checks and
  remaining review. Stop on disagreement and restore the private copy.

## Reasoning and recovery

A lease acquired while a standard descriptor is vacant can occupy that slot.
Filling all three before allocation preserves the separation required by both
launch paths. Stream failure must not change a refusal into permission. Test
separation in actual child processes. This argument cannot establish external
custody lifetime. Leave managed acceptance outstanding until a matching
consumer is independently qualified. Revert this integration as a unit if the
launcher contract regresses. Do not deploy the candidate.
