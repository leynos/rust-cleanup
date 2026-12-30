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
- [x] EP-L2. Merge main without rewriting the original work. Adopt the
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

## Integration observations

- [x] EP-L2. The combined launcher matches bfc7b28f. The first focused run
  passed 192 tests and failed one because PR103 replaced the old diagnostic
  function. Adapt the refusal test to the new two-argument writer. Its
  exclusive lease assertion still runs inside the synchronous diagnostic. This
  test and fourteen standard descriptor cases passed together.
- [x] EP-L3 negative control. The first private export left the installed
  console command pointing at the unchanged checkout, so all fourteen cases
  passed despite the edit. Discard that comparison. Pin the private source
  directory in the child environment on all three runs. All fourteen passed
  before and after restoration. Omitting the initial fill failed eight cases,
  covering each pair of absent descriptors and all three absent together in
  both launch modes. Single absences did not detect that fault.

## Review 8214852373 and stream refusal

The integrated 39cbfd9e passed all seven local checks with 2239 tests, 515
skips and five snapshots. CodeScene checked 68 files against 089e7954. That
interpreter did not exhibit the import-time occupation of a vacant descriptor
reported in #152. Keep EP-L3 open until that prerequisite is integrated.
Preserve the distinction between a caller's real stream and a descriptor taken
over during imports.

- [ ] EP-L4. Extend the installed strict refusal test with an absent standard
  error and a real failed write. Reuse its private marker pipe, fixed child
  command and workload sentinel. The launcher must still refuse with status
  two, publish the exact descriptor handoff marker and leave both standard
  output and the sentinel untouched. Retain a working diagnostic case as a
  positive control. Plant loss of the marker during failed reporting in a
  private source copy. Require a failing assertion between passing runs. No
  change to the protocol, worker policy or consumer follows. Repeat ordered
  gates and review the resulting integrated source.

### EP-L4 control results

The installed strict descriptor refusal returned status two with the exact
marker in each case. Standard output stayed empty and no workload sentinel
appeared. The positive control produced a diagnostic. In a private source copy,
skipping marker publication when standard error was absent failed only the
closed case between two runs of three passing cases. The broken pipe had no
reader. This tests the failure path independently of the successful handover
correction in #153. EP-L3 remains open for that integration.
