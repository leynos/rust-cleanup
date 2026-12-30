# Carry the shared measurement boundary into pressure recovery

Roadmap 4.1.1, PR132. Supplement [the adopted plan](marathon-4-1-1.md) under
the owner's standing authorization. Keep the original PR head
44129e2462eb481dd09f15d4dc34a214f8e6adf6 over PR131
3c074b78ac913c4ed85cf0d026732777aa7cbdd5 intact. The PR still targets
marathon-3-2-2. Integrate once that predecessor incorporates the qualified
attempt and reporting changes. Do not wait for 3.2.3 to test the pure policy.

## Contracts and dependency changes

Apply design sections 5, 6, 11.5 and 11.8, ADR001 as amended and ADR002. A
filesystem starts with its actual usage, selected mode and fixed positions. A
whole operation and a group operation update that same observation. The first
valid measurement strictly below the exit watermark suppresses every remaining
operation there. Equality, a rise or unchanged usage grants no credit. An
unknown reread stops all later mutation there, suppresses that mode write and
leaves pressure unresolved. A different filesystem proceeds on its own history.
The initial unavailable reading remains a separate case. No status change to
normal mode and no threshold or age change are proposed.

The predecessor now requires normal group measurement without a watermark.
Reuse the existing PR132 remover-entry wrapper, warning buffer and original
exception preservation at the earliest applicable layer in PR130. Check the
forward merge for exactly one measurement per entry, even for a refusal at the
first removal call. A copied preservation reason must never spend a reading. A
pre-entry refusal spends none. Use the qualified interrupted prefix from PR127
and retain PR131's complete ordered stage validation, including the withheld
tail. Keep outer lease time charged for usage measurement and publish warnings
after both guards unwind. A sink failure during unwinding must preserve the
original exception. No new port or persistence format.

## Milestones

- [x] EP-P1. Challenge the dependency changes and inherited tests. Compare
  test scripts with the strict hysteresis and state contracts. Verify actual
  candidate ancestry, original review status and line budgets.
- [x] EP-P2. Integrate the qualified PR131, preserving the earlier shared
  callback. Run the five reference histories and generated sweeps with
  deterministic getters and separately owned real temporary files. Include
  explicit equality, a rise, a first-call interruption, partial loss with
  another profile waiting, recovered whole-only exit, second filesystem,
  missing measurement, failed mode write and a claim-free dry run. Check status
  3 separately from event and warning assertions. Never fill a mount.
- [ ] EP-P3. Repeat the original eight policy and five timing or delivery
  mutations in leased copies. Require focused failures between passing controls
  and preserve counterexamples. Verify the exact candidate and review evidence
  before forwarding to 4.1.2. Leave native stress, release, deployment and any
  slow-group policy amendment outside this change.

Run make fmt, inspect the diff and CodeScene, then make check-fmt, typecheck,
lint, test with two workers under the shared lock, audit, markdownlint and
nixie. Inspect hosted CI, Act and triggered native jobs separately. Retain the
inherited 53 net production, 1245 test and 38 non-plan documentation lines as
the starting comparison. Limit integration additions to 60 production, 120 test
and 60 prose lines, retaining 400 lines per module. Review any further
expansion first. Roll back only this branch's changes, preserve original
worktrees and log exact receipts in the leased ledger.

## Review 8207838414

PR130 now owns the normal remover-entry observations and preservation of a
primary interruption. Retain its controls and PR131's ordered correspondence.
Test true pressure with configured thresholds and observable prior state. The
existing partial-failure continuation at 82, 78, 74 exercises a second profile
but never needs the later unit. Add a rising reading after partial failure and
an equality reading after the next profile, then require the next unit's lease,
output removal and final observation below the watermark. Compare that trace
with recovery and unreadable usage at the first reread. Check a premature stop
on the private copy. Reuse the existing pressure history and failed unlink
fixture. A scripted mount distinguishes policy histories only.

Check the previous mode after a failed reread and the originally selected mode
after recovery. Exercise an actual save error separately. Check the return
code, warnings and recovery events independently of failed group counts.
Earlier receipts qualify only their own revisions. Repeat these controls after
the single forward integration. Leave the pressure policy unchanged.

## EP-P3 forward integration

Review 8209074013 assessed 71f8146c. The original seven gates passed with 3,486
tests, 777 skips and nine snapshots. The forward join takes PR131 at e25acd75
and preserves its exact member and competing error controls. Both the pressure
tests and implementation merged without manual resolution. Retain both sets of
import exceptions and count 96 generated properties.

The rehearsal passed 78 checks and one snapshot. The tracked runtime, tests,
documentation and project configuration matched the resolved rehearsal byte for
byte before this receipt. All thirteen isolated faults failed three times each
with passing controls before and after, for 39 failures and 78 passing
controls. These cover the strict comparison, entry and refusal cost, shared
budget, stop before leasing, reason, completion, persistence, time limit, stop
precedence, warning delivery, finish and recording. Recheck the seven gates and
hosted review before promotion. The rehearsal establishes no installed or
native stress result.

### EP-P4. A mode write can fail after measured recovery

Review 8219952248 distinguished losing the reread from failing to save a valid
selection. The former suppresses the write. The latter must preserve the prior
document and report the failure without erasing the measured work. At dc20d606
the seven gates passed with 3,552 passes, 748 skips and nine snapshots. The 82,
84, 75, 74 sequence contains no whole operation. Generated histories have at
most one whole operation. Keep EP-P3 open for formal review.

- [ ] Reuse History, RecordingSink and the real registry with two independent
  targets and a prior normal mode. Enter pressure, reclaim one group, observe
  recovery and leave the next unit unleased. Fail the state replacement only.
  Require the original error, unchanged document, no temporary sibling,
  distinct successful group and failed state events, bounded diagnostics and
  released lease. Contrast a successful save. Limit this addition to 60 test
  lines. Keep the command status contract under its existing separate tests.
- [ ] Label the failed save as successful in an isolated copy. Only the
  failure case should fail between passes. Repeat the pressure and persistence
  suites, CodeScene, gates and assessment. Do not change the shared callback in
  this test repair. The pre-dispatch stop distinguishes a skipped stage from
  recovery achieved during work. Preserve both labels in any subsequent
  refactor and keep every reread after guard release but inside the unit lease.

### EP-P5. Check the measured outcome independently of the mode save

At becf060e the seven gates passed with 3,554 tests, 748 skips and nine
snapshots. All 56 focused checks passed. Misreporting the save failed only the
unsuccessful replacement case between passes. Review 8221015364 found that the
paired test checks group totals and save status without directly checking
measured recovery. A failure to persist a mode cannot change the already
measured exit. The preview must report skipped and the destructive run must
report reached, in that order. Neither run should report unresolved pressure. A
failing save raises before returning a group projection. Keep per-group reason
assertions in the existing completed histories.

- [ ] Check the two recovery events and absence of warnings in both cases.
  Use the existing sink and History in at most six additional test lines. In a
  private export relabel a reached exit as not reached without changing the
  readings, group totals or save. Require both cases to fail between passes.
  Repeat focused checks, CodeScene, the seven gates and review. Retain EP-P4 if
  a public result would have to be fabricated. No runtime change or further
  invocation is needed.
