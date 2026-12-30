# Extract the fixed reclaim-unit batch (3.2.1)

## Scope and decision

Review 8216579753 measured PR130 at 64f6a9c6 against PR129 f446057a. The 2,315
lines of code churn exceed the original 2,200 limit. The 92 configuration and
140 documentation lines fit their independent ceilings. The extra directed
cancellation and full-capacity tests must stay. Compressing the assertions
makes review harder. Increasing the budget is excluded. Retain the exact
internal unit dispatcher, guard handling and batch suite as a predecessor. This
creates another review and gate run but leaves room for the caller repair. Join
into PR130 by merge and retarget it without rewriting history. Preserve the
earlier scratch copies unchanged.

Base this work on PR129. Follow design sections 11.4 to 11.6 and ADR001
amendments A1 to A3. Leave CLI dispatch, cross-filesystem selection, outcome
projection and pressure to their existing PRs. The batch is an internal caller
of attempt_group, never an alternative remover. No live fixtures, installed
acceptance, changed deadlines, reordered groups or release here.

## Invariants and tests

A unit owns one finite sequence from a frozen plan. Each iteration consumes one
position. Refusal cannot increase the remaining positions. The sets of stopped
targets and profiles only grow, so interleaving cannot revive one. The outer
lease encloses every inner guard and is released on interruption. A secondary
release error can annotate the primary and must propagate when alone. Test busy
and uncertain leases, changed mappings, refusal followed by a sibling, failed
usage, the clock boundary, 512 busy positions, an interrupted real outer lease
and generated interleavings. The oldest slow group can still prevent progress.
This work makes no fairness claim.

## Execution and recovery

- [x] EP-U1. Compare the three code blobs to 64f6a9c6. Update the inventory,
  layout and developer guidance. Check the guard and lease tests with pytest
  and the inventory enumeration. In a private copy forget a profile stop and
  require the interleaved or generated test to fail between passes.
- [ ] EP-U2. Check CodeScene and run make check-fmt, typecheck, lint, test
  with two workers under the shared lock, audit, markdownlint and nixie.
  Recount against PR129. Require hosted checks and source review. If a
  dependency changes, recheck identities and rerun affected cases. Keep PR130
  on its current base until the new predecessor is ready for adoption. Abandon
  a failed extraction without changing published history.

## Progress

The original plan and implementation remain accessible on PR130. This branch
starts at its published predecessor. The owner authorized the split within the
existing roadmap. No safety decision is reopened.

## EP-U1 evidence and review 8216742927

Compared against 64f6a9c6e5a0202a55c3d9e4d0fb05f804faa2dc. The original three
blobs account for 674 lines. Verify these identities again after the join. Keep
command tests, refresh and global selection in PR130.

- rust_cleanup/group_attempt.py at bfbd13f8f982d0dd417c4fa73bad0c63d5bd475b.
- rust_cleanup/group_batch.py at 1cbfefb06ea19831fedc1fa7a9f422c43700e57e.
- tests/test_group_batch.py at b0106cdb200f661db5f2ad9288fe2656f3b00cdc.

The first 80 focused tests passed. Forgetting the profile stop broke four of
six cases including generated histories. Restoring it passed all six. Review
added a direct 513-position call and four release combinations in
test_batch_boundaries.py. Each subsequent fault ran alone in a private copy
between runs of fifteen passing controls.

- Forgetting the target stop broke the active interleaving's completed list.
- Removing primary protection independently at either release replaced the
  initiating interruption with the release error in its corresponding case. The
  controls check both release counts, exception identity and exact note.
- Changing the batch comparison to strict greater-than permitted an extra
  removal.
- Omitting the acquired-unit comparison entered a target with either a missing
  handle or the wrong unit. Both call-sequence comparisons failed.

The duplicated regions in the dispatcher and boundary tests were typing import
blocks. Keep imports local. CodeScene flags mean complexity 4.88 in
group_attempt (previously 5.33) and 4.14 in group_batch. Preserve the reviewed
code for this extraction. Consider changes to those branches only as a separate
refactor with the same fault controls.

## EP-U3. Preserve target stops observed behind profile stops

At e58161ed, the seven gates passed with 3,411 passes, 743 skips and six
snapshots. Review 8217449926 identified a wider stop that could be lost. A busy
debug profile can hide a subsequent changed unit mapping for that same profile.
A later release profile could then run if the mapping returns. The resolver
already observed the change. Preserve it without another lookup.

- [x] Reproduce both a moved and an unreadable mapping behind the busy
  profile. Include an independent target on the same unit that must still
  complete. Require no subsequent guard for the affected target and no revival
  after restoration. Retain the busy-only control.
- [x] Record the first target failure before applying any profile veto.
  Preserve earlier target reasons. Document the acquired handle's unit
  requirement for partial dispatch while retaining release-only compatibility
  for whole targets. Check missing and wrong handles. Repeat directed tests,
  generated histories, CodeScene and seven gates before joining PR130. Original
  source equivalence applies to EP-U1 only. The caller must adopt this repair.
  No change to global selection or recovery policy follows.

### EP-U4. Distinguish an absent unit from an absent handle

Review 8218109798 accepted the EP-U3 correction at 2b8d18a1. Both mapping
faults had allowed the release group to run. After repair all 35 focused tests
and seven gates passed with 3,414 tests, 743 skips and six snapshots. The
initial PR130 integration passed its 97 focused tests. Review identified two
additional controls. No change of runtime policy is needed.

- [x] Attempt with an acquired release-only handle. Require release once,
  no guard and an unknown lease reason for every position. An absent attribute
  cannot be replaced with the requested unit. Make that substitution in a
  private copy and require the new test to fail.
- [x] First stop the target for an active build. Resolve another position
  to a different unit, then restore its original mapping. Check all three
  reasons, one guard and no removal. Overwriting the first reason must fail
  between passing runs. Keep the existing narrow-profile control.
- [x] Expand the module description to record both stop scopes and which
  component owns selection. Recheck CodeScene, seven gates and hosted review.
  Preserve the previous receipt if either fault is missed. Do not repeat the
  downstream join while the predecessor is under review.

### EP-U5. Protect the primary error during recording

At 67ea9640 the 37 focused cases and seven local gates passed with 3,416
passes, 743 skips and six snapshots. Treating a release-only handle as bound
and replacing the first target stop each failed a single directed control
between passes. Review 8218897944 confirmed the scoped implementation. EP-U2
still requires the final hosted and review checks.

The Testing row in 8217398852 identifies a separate error boundary in the
attempt imported by this dispatch branch. Release coverage alone cannot
exercise a recording failure. Keep the existing port and scripted World.

- [x] Interrupt during the running check and fail the recording callback.
  Require one cancelled preservation, original exception identity and only the
  operation and type in its note. Also fail recording after a successful
  removal. The recording error alone must propagate. Check each release and the
  removal count in both cases. Limit the addition to 45 test lines.
- [x] Remove the recording protection alone in a private copy. Only the
  interrupted case must fail between passes. Repeat the focused suites,
  CodeScene and seven gates. Refresh the saved check. No runtime change or new
  reason is authorized. Keep the prior controls if either release is missed or
  the initiating exception changes.

### EP-U6. Record partial work under competing failures

Review 8219745803 confirmed EP-U5 at 86f37bcb and identified the missing
failed-removal variant. All 56 focused checks and seven gates passed with 3,418
tests, 743 skips and six snapshots. CodeScene found no issue. Only interruption
failed without recording protection. Review and downstream adoption remain
separate from these results.

- [x] Extend the scripted batch suite by at most 35 lines. If removal returns
  a failure after one member, propagate the recorder exception. If removal
  itself raises after listing two members, propagate that original exception
  and annotate it. Both records must report failure and only the first member.
  The last listed member is uncertain on an exception. Require one record, one
  attempted removal and one release of each guard. No runtime change.
- [x] In a private copy retain the uncertain last member. Require only the
  raised case to fail between passes. Repeat focused checks, CodeScene, seven
  gates and review. Keep EP-U5 separately reproducible if the fixture cannot
  distinguish these exits.

### EP-U7. Check time spent resolving and target stop histories

The updated Testing rows in 8217398852 distinguish the two clock reads in
_held. An expired lookup consumes the current position as well as the suffix.
For each target the earliest target refusal in a prefix determines all later
results, independently of profile order. A busy profile cannot hide the first
changed mapping. Retain EP-U6 and use the same gate run for this milestone.

- [x] Advance time only inside the resolver. Contrast a lookup just below the
  deadline with one exactly at it. At expiry require no profile guard, one
  lookup and both positions preserved after the outer release.
- [x] Generate up to 24 positions with interleaved targets and profiles under
  free, busy-profile or active-target conditions. Vary the mapping per row
  among stable, moved and unreadable. Derive expected outcomes from each
  target's prefix, check exact order and guard counts and update the inventory.
  Use existing World and batch helpers. Bound both additions to 90 test lines.
- [x] Omit the second clock check, then overwrite the first target cause, in
  separate copies. Require each control to fail between passes. Repeat gates
  and review. No new runtime policy or measured host timing follows.

### EP-U6 and EP-U7 evidence

At f44fa3e3541939b91da4e620da3ad61c90a6a093 over f446057a the Python diff added
966 lines and removed 12. All 61 focused checks passed. Each of the three
omissions above failed between passes. CodeScene found no new issue. The seven
gates passed with 3,423 passes, 743 skips and six snapshots. Hosted runs
52746782307 and 52746782484 passed. Run 52746782400 passed version selection
and all six Cargo witnesses, including 1.99.1 and 1.100.1. Drift was skipped.
Review 8220408497 identified that the uncovered column described generated
inputs. Correct it to list the remaining limits. This receipt covers the
dispatcher before caller integration. Review of the integrated stack remains
open.

### EP-U8. Empty and unreadable batches

The refreshed checks on 3e65eedb in review summary 8217398852 identified two
untested exits. The seven local gates passed with 3,423 passes, 743 skips and
six snapshots. Assessment 8221849900 found no dispatcher defect. Keep EP-U2
open until the current gates and review settle.

- [ ] An empty batch has no positions and must make no calls. Reuse World
  and the existing recording lease to check both acquisition and release. An OS
  error resolving a repeated target behind a busy profile must stop that target
  before another guard, but allow a different target. Extend the existing
  mapping cases and require exact guard counts. Check the wrong-device reason
  independently. Expand both module descriptions.
- [ ] Omit the empty return, OS handling and device refusal independently
  in private exports. Each must fail the corresponding case between passes.
  Keep the existing cap and clock controls. Run dispatcher checks, CodeScene,
  all seven gates and review. Use at most 45 changed Python lines. Discard a
  case if it merely checks a mock without observing the dispatcher. No
  production change follows.
