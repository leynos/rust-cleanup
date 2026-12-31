# Carry standard stream handling into custody (#70, roadmap 4.2.1)

## Purpose and bounds

PR114 at 44adc543 targeted main. Its original base predates the PR103 merge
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
- [x] EP-L3. Run the printing, launcher and custody tests. In a private copy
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

- [x] EP-L4. Extend the installed strict refusal test with an absent standard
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

### EP-L3 integration after review 8215460826

Join PR153 at f89bf00068b51217ac4c0a6936efb34f1469ee97 into 596d268c. Verify
that lease_streams and its printing tests match PR153 byte for byte. Repeat the
strict refusals, launcher, custody and printing suites together. Keep the
marker and stream controls independent. The pre-initialization shell-wrapper
observation in PR153 remains outside the qualified boundary. No change to the
Buildlimits consumer or handoff accompanies this join. Record both the
immediate parent comparison and the full PR against main.

### EP-L3 separate prerequisite

Issue 152 remains a separate prerequisite in PR153. Its final evidence join at
0ab21cf63b3913b86ca158892bb5e50d8d5bb8b0 changes only the predecessor's plan
from f89bf000. Both runtime and tests remain identical to 9b436615, which
passed the seven gates with 2,261 tests, 515 skips and five snapshots. Keep the
direct base on PR153 until it merges. Retain the pre-initialization limitation
and the separate consumer qualification requirement.

### EP-L3 and EP-L4 source receipts

At e8fc39bdd49b63f9908261aac4c81baa23846f08 over 0ab21cf6 all seven local gates
passed with 2,261 passes, 515 skips and five snapshots. CI 52742070692, Act
52742070703 and the versions and six witness jobs in 52742070741 passed. The
drift job skipped. All 222 focused cases passed at 9b436615 with identical
runtime and test trees. The three refusal controls above and the eight missing
stream failures cover distinct paths. PR153 at 9e94fc8a changes only its plan
from 0ab21cf6. Review 8218062092 found no confirmed runtime defect within its
inspection. Existing requests for changes still require reconciliation.

The source checks do not qualify a consumer. Buildlimits PR168 at 43a6e6e1 pins
9b436615. Keep the separate service test, PR167 reconciliation and the startup
limitation in issue 152 open. No launcher or host change follows from recording
these checks.

## Landing on main

- [x] Rebase onto main at fb414998 with b4cf0159 as the boundary. The linear
  replay dropped the integration merges. A closing commit restores their
  resolutions, giving the tree of a three-way merge of f25b9dbf into main.
- [x] EP-L5. Move the release rule into `custody_policy.may_release_custody`.
  Rename the offer check for what it covers. Return a `LeaseStatus` or a
  `RejectedLease` from batch acquisition, with the marker check supplied by the
  launch command. The wire protocol is unchanged. Planted faults for release on
  unknown or populated scopes, a dropped marker screen and a skipped unwind
  each failed the lease and custody tests.
- [x] EP-L6. Repair four faults before publication. The first is a lock left
  held, fixed in two commits: one for a raising screen, one for a raising
  second target. The other three take a commit each: keep a repeated descriptor
  number inheritable, contain a diagnostic `OSError` in the custodian, and keep
  a validation failure primary when a close also fails. No repair brings a
  release forward. Production cannot repeat a descriptor number today.
