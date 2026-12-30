# Reconcile reached pairs with mode-independent group observations

Roadmap 4.2.1, PR135. Adopt [the original programme](marathon-4-2-1.md) and
fa08bc888dce3a71aea4e3cd2f7f366a0950e775 over PR134
698f2b45bbe52bbf3b99b1233c5e1adaafd1fd6d. Integrate once the immediate
predecessor contains both the mixed-state and installed qualifications. Retain
the original receipt on its source. The owner authorizes the execution of this
plan within design sections 5, 6 and 11, ADR001 as amended and ADR002.

## Proof and limits

The physical trace starts with the initial observation. In a real run each
entered group operation consumes one more observation, even on refusal inside
removal. Whole operations consume another only under a recovery watermark.
Hence a normal reread loss is reachable only through a group. An absent
baseline, dry run or pre-entry group veto cannot establish this pair. With
unchanged axes the normal and reread-loss pair should move from excluded to
reachable, raising witnessed pairs from 991 to 992 of 1214. Check this
prediction by independent enumeration before updating any receipt pin.

Keep the first-stage setup universe, the observed trace and the independent
exclusion derivation separate. Observe physical reads in order. A false count
alone cannot demonstrate execution. A failed normal reread must suppress a mode
write without status 3. Keep the later custody axes separate until PR136. No
new runtime policy, pressure simulation against real volumes, deployment or
unbounded process runs.

## Milestones

- [x] EP-X1. Challenge this supplement and verify the old projection excludes
  the new legal pair. Reuse the matrix subject, timeline, independent pair
  rules and bounded receipt. Keep constants unchanged until the reduced
  product, observed universe and deterministic assignment agree.
- [x] EP-X2. Integrate the qualified predecessor and check the actual normal
  loss trace with a real group. Generate and verify the new membership and
  witness digests. Re-run directed cases, generated forests and all process
  controls. Drop a sole witness, move a read before removal and suppress the
  normal observation in private copies. Require specific failures between
  passing controls. Reject skipped, duplicated or incomplete terminals.
- [ ] EP-X3. Use a fresh serial receipt directory in leased evidence. Keep
  project gates distinct from serial receipt collection. Run make fmt, staged
  CodeScene, check-fmt, typecheck, lint, test with two workers under the shared
  lock, audit, markdownlint and nixie. Check hosted results, exact parents and
  review. Keep historical fixtures and record bounded failure and teardown
  evidence. No additional runtime change. Review more than 120 new test lines
  or a new abstraction before expanding.

## Challenge 8208763901 and rehearsal

Keep all pins provisional until the independent projection, observed command
and serial collection agree. A rehearsal on PR134 at `9825e6c1` found an extra
launcher row despite identical property sets. Removing that duplicate then
exposed a stale count. The corrected inventory has 99 generated properties. The
inventory check and 25 matrix checks passed in the rehearsal. Recheck the
committed parent, including its wheel receipt, before the join.

The reduced projection has 297 reachable pairs and the unchanged setup universe
has 622 pairs. The additional reachable execution pair is a normal group
followed by observation loss. Require all three entered removal outcomes to
consume that reading. Give no such credit for an untouched group or normal
whole-target work. Keep the independent enumeration separate from production
timing and from the prepared inputs.

In both layouts the interruption cases now inspect the actual disk, including a
missing first member when the failing unlink already took effect. A failed
attempt cannot claim that unconfirmed member. A later call can establish a
previously confirmed prefix. Replay these cases alongside the original directed
controls on the integrated subject.

The joined detector grouped fourteen type-only import blocks into one existing
matrix family. Confirmed every range starts at TYPE_CHECKING. Retain the
original rationale and follow-up. No executable statements are shared. Staged
CodeScene compared the merge with the older PR135 side. The three reported
modules are byte-identical to PR134 at `811c9510`. Recheck the actual PR diff
against that base separately.

## Exceptional timing review 8210718928

The first serial rehearsal at 8b43f3cf passed 29 controls and all 142 cases
with 992 reachable pairs. The assignment is provisional. Moving the reading
before the interrupted removal passed all six interruption cases. The earlier
oracle checked the two readings only after cancellation. Reuse the scripted
usage callback and existing lock observations. Require the disposition to be
delivered, the inner locks to be free and the outer lease still held at that
second reading. Observe in the callback and assert after unwinding, because a
secondary exception during recording cannot replace cancellation.

The same premature read now failed all six cases. Restoring the production
order passed all six. The first receipt gate run stopped while queued for the
test lock. Repeat on the corrected source, including separate timeline and
contract tests outside the 142 serial terminals. Retain the same assignment
only if the independent reduced pairs and all observed digests agree.

## Source qualification

The [joined receipt](../design/combined-matrix-2026-12-30.md) agrees with the
predicted additional pair. All seven local gates passed. CodeScene checked all
18 eligible files on the original join against PR134 with no findings. The
exceptional timing repair passed its staged delta. All 22 separate tests
passed. The serial and distributed results are distinct. Keep EP-X3 open for
hosted results and review. Continue the pending-custody expansion in PR136.

## EP-X4. Observe the actual recorded prefix at reread

Review 8215831067 found that entering the observer could precede storage by the
real sink. The second measurement must see exactly one failed disposition
already stored. Zero records means that delivery was premature even if an
identical record arrives before cancellation finishes.

- [ ] Use the existing matrix_attempts.adapt constructor observer to retain
  the real GroupExecution object. Freeze its records inside the usage callback,
  never after unwinding. Remove the proxy record list. Preserve exception
  identity, both lock checks, the exact confirmed prefix, physical survivors
  and the two ordered readings. Keep assertions outside cancellation handling.
  Correct the superseded normal-mode constraint in the original plan.
- [ ] In a private source copy defer the production append until after the
  measurement. Require the original six cases to miss the fault and the
  repaired six cases to reject it between passing runs. Repeat focused timeline
  and matrix tests, CodeScene and the seven gates. The earlier serial receipt
  remains historical. No change to runtime or custody follows.

Review 8215949148 requires an independent oracle because cancellation returns
no command outcome. Use the existing adapter in the directed test support
module to capture each original execution unchanged. Only interruption tests
need this view. Freeze the records of every captured instance during the second
reading. After unwinding require exactly one instance, one sample and one
record for the intended target and layout. Compare with the handwritten prefix
and physical survivors. Repeat both timing controls.

### EP-X4 qualification and installed verifier dependency

Before 16240843 the original tests missed a delayed append. Observing the
execution at measurement time rejected all six delayed appends and all six
early reads in private copies. The unmodified cases passed before and after.
The seven local gates passed after Markdown corrections with 3,851 passes, 784
skips and ten snapshots. Hosted CI, Act and the Cargo witnesses passed,
including the final 1.100.1 job 163165355389.

Join PR134 at 46b13a2e. Its installed verifier and fixtures now require a
runtime pin. The directed matrix uses the checkout and cannot establish an
installed result. Recheck both suites and the runtime tree identity before
forwarding this dependency through PR136 to PR144 for serial qualification.

The join passed the seven gates with 3,864 passes, 784 skips and ten snapshots.
Include the later manual repeat instructions at 4a70011f. Compare every
non-plan byte with the gated tree and repeat documentation gates before
publication.

### EP-X5. Preserve the measured prefix after unwinding

Review 8217215970 found that the observation at the second reading does not
constrain the final exceptional list. At bcc12579 a private copy clearing
records in the dispatch exception handler still passed all six directed cases.
Require the live records after propagation to equal the sampled singleton. This
also excludes duplicate appends after the reading. Keep the physical survivor
and guard assertions. Repeat the omission between passing controls, then the
serial matrix and seven gates. A serial source repeat does not update the
installed receipt. Keep PR136 and PR144 responsible for their own exact-source
evidence.
