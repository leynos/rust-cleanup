# Qualify conservative group-attempt interruption records

EP-A5 is complete at 07cf6fef for roadmap 3.1.2 in PR126. EP-A3 remains open
for review and qualification. This delivery plan covers its existing attempt
primitive and one bounded accounting repair. The parent programme remains
[roadmap-3-1-2.md](roadmap-3-1-2.md); its full failure-history, real-Cargo
rebuild and command-integration obligations are not completed here. The
standing owner authorization permits reviewed execution without another
approval question.

## Purpose and observable result

An interrupted deletion must never count an original file as removed just
because its old parent name disappeared. On an unexpected exception, record a
confirmed prefix of member outcomes, discard the final uncertain name and
retain the original exception. A failed record can have no confirmed members
and still mean that files may have changed. Later pressure recovery must reread
actual usage for this case.

## Accepted basis and prerequisites

Preserve ADR001 A1-A3 and A6, ADR002, fixed plans, participating-writer
exclusion, whole-target veto and held-directory confinement. No command may
call the attempt yet. This branch begins at stopped PR126 head
464b1a86db5e6d64a2645106b24f4cd4a6ecb699. Preserve that original worktree/ref.
Adopt the final qualified PR123 predecessor once it is stable; do not
substitute its current planning head for future native acceptance. Do not
continually restack the upper stack while PR123 is under qualification.

The private-tree counterexample in guard-review-dec29/
pr123-interrupt-accounting-counterexample/receipt.json copied the exact
upper-layer anchored.py (SHA-256
ed91bc12b33f37d5c28acaec42abe1fdb739feb61ba0b54bda357fd287410ad4). After moving
the parent within that owned fixture, entry_gone returned True while the
original output bytes survived. No Cargo or real agent tree was used. Source
review8194559336 requires a confirmed-prefix contract and explicit
empty-failed-record pressure semantics. It did not independently inspect that
private receipt; regression tests must make the defect reviewable in source.

## Invariants and proof sketch

The certified remover appends before unlink, and pops the attempted name on an
OSError. At an unexpected exception, the final remaining name may be uncertain
or already confirmed: closed original parent handles are unavailable to the
caller. Reopening a name cannot recover that original identity. Unconditionally
discard the final remaining name and keep only a conservative lower bound on
completion, while preserving the original exception. For example, A succeeds, B
is appended then popped on OSError, and cleanup is interrupted: dropping A
records no member although A was removed. Test and document this intentional
undercount in both completed-member and affected-target projections.

Use a private entered-remover flag, set immediately before ports.remove and
retained through guard release. Unexpected exceptions before that flag produce
PRESERVED. Exceptions after it produce FAILED/may-have-changed, including
before the call/first append, after append/pop and after normal return during
guard release. Do not infer whether removal began from the final list's
contents. Normally returned refusals retain their existing path. This changes
no predecessor API, port or GroupDisposition schema. The existing list and flag
do not distinguish every successful tail from an uncertain one; measured
pressure recovery, rather than an optimistic member count, determines actual
recovery.

A3's original held directory can be moved by an uncooperating actor; no
universal outside-target race-freedom is claimed. A6's process inspection
remains an observation, never a lease. The original exception propagates after
the record; recording failures and repeated interrupts retain the programme's
explicit limits. Estimated bytes are never measured recovery.

## Scope and reuse policy

Reuse GroupDisposition, GroupState and existing attempt ports. No new public
field, wire token, lease convention, remover, unlink or process API is added.
The existing record permits FAILED with no completed members. Preserve
GroupCounts compatibility: affected-retained-target counts are not an exact
count of every possibly changed target after interruption. Later recovery must
use FAILED state, rather than requiring that count or a nonempty member list,
to decide whether to measure usage again. Verify this explicitly at its
existing command/pressure integration layer; do not import that composition
prematurely.

Remove the PR126-only entry_gone call/helper and its misleading documentation
after confirming its complete call graph. It is absent from the accepted
predecessor's API. Reuse the existing World/attempt fixtures and actual guarded
remover fixtures. Keep atomic integration, behavioural repair and any necessary
refactor distinguishable in the same reviewable PR.

## Milestones

EP-A1: publish this planning checkpoint, challenge dependency,
confirmed-prefix, failure/count semantics and non-vacuity, and adopt
substantive findings. Record the exact qualified PR123 prerequisite when it
exists. No deletion runs now.

EP-A2: forward-merge that predecessor once and implement the bounded repair.
First reproduce the defect with a regression in an owned synthetic tree. Cover
interrupts before append, between append and unlink, after unlink, and after a
confirmed prefix, for KeyboardInterrupt and unexpected ordinary exceptions.
Include parent disappearance, parent replacement/link substitution and moved
original output survival. Preserve lock/guard release and original exception.
Use handwritten expected prefixes and independent actual filesystem checks;
never derive expected completion from the disposition being tested.

EP-A3: qualify the existing complete attempt layer, not only the repaired rows.
Run original order/veto/unreachability tests, property and differential cases,
held/missing/replaced lock controls and real guarded positive removal. Plant
old-path absence-as-proof, retaining the uncertain tail and empty-failed-as-
preserved faults. Require the new controls to reject them, preserve logs and
restore exact source hashes. No mocked OS witness replaces actual Cargo. Run
required pinned native witnesses on the integrated head; keep per-version
execution/skips and running-module25 cases explicit. No local Cargo build.

Then run make check-fmt, make typecheck, make lint, serialized make test
PYTEST_XDIST_WORKERS=2, make audit, make markdownlint and make nixie in order.
Use the single lease-area marathon-ledger-dec28/marathon-full-pytest.lock for
full pytest. Inspect actual CodeScene content. Update guides and the programme
plan, publish the milestone, inspect exact-head hosted checks and request the
whole own-plan assessment. Keep the overall roadmap task unchecked until all
remaining programme layers are qualified and integrated. Follow ordinary review
policy; no review/CI bypass or deployment follows.

## Tolerances and recovery

Against the qualified incoming PR123, retain this layer's accepted original
source budgets. The interruption repair itself permits at most60 net production
lines,200 net test/support lines in at most one new test module, no
configuration change and80 net non-plan prose lines; each Python module stays
below400. Review any larger repair before execution under standing
authorization. No original history is rewritten. All noncommitted
receipts/patches use renewable scratch leases; expiry is review, not deletion.
Test trees are separately owned; never operate on a real agent target or start
host account/service fixtures.

## Progress and outcome

- [x] Preserve original stopped branch and create isolated auxiliary worktree.
- [x] EP-A1: reconcile source/plan challenge and qualified prerequisite.
- [x] EP-A2: integrate and implement the conservative repair.
- [ ] EP-A3: qualify all own deliverables, publish and reconcile review.
- [x] EP-A4. Generate earlier and remaining files and pin both extremes.
- [x] EP-A5. Interrupt lookup between setting the entry flag and the call.

The initial planning checkpoint has been superseded by the receipts below.

## Reconcile source challenge 8195007827

Do not infer whether removal began from the final mutable list. The certified
remover can append, pop after OSError and then encounter interruption during
cleanup. Choose a private attempt-progress record containing its existing
member list and an entered-remover flag, set immediately before ports.remove.
This changes no predecessor/API/port/record schema. The record belongs only to
this attempt's control flow, rather than a general transaction abstraction. An
unexpected exception after entry is conservatively FAILED/may-have-changed,
including before the first append; exceptions before entry remain preserved.
This may cause an extra pressure reread without claiming any removed path. It
avoids assuming that a popped operation proves no filesystem change and
requires no new lifetime protocol. Update the programme's former before-append
rule explicitly when the qualified predecessor is integrated. Do not silently
reuse that earlier narrower claim.

Real guarded-remover tests must reach before append, between append and unlink,
after unlink and cleanup after append/pop. Cover unlink and owned-directory
rmdir, each with and without a confirmed prefix, plus unexpected ordinary
exceptions and KeyboardInterrupt. Move an original held parent before unlink
and assert its original surviving bytes at the moved location; test a distinct
replacement and a symlink separately. Assert original exception identity, one
record, handwritten confirmed prefix and guard release. Preserve A3's explicit
identity-check/unlink race limit. Update old interruption expectations, not
merely add passing tests alongside contradictory assertions.

For an empty FAILED record, assert failed1, completed_member_paths0 and
affected_retained_targets0. Document the count limit in both guides/programme
and verify FAILED-based usage rereads at the later composition layer. Map each
original attempt-order, veto, refusal, guard and unreachability obligation to
its test/fault control. Preserve the parent three-in-three fault requirement.
Native integrated acceptance includes35 unlocked-attempt and25 running-module
cases across the five certified Cargo rows, with actual version/skip counts.
Missing required platform/native evidence stays open.

All account/service fixtures require disposable owned Podman containers. The
repair ceilings remain separate from original milestone budgets; only one new
focused test module is allowed. No deletion or attempt implementation has run
for this revised checkpoint. Challenge the conservative entered-remover rule
before EP-A2; do not guess at a stronger kernel absence proof.

Source confirmation8195235188 accepts the private entered-remover choice and
requires two clarifications now adopted above: conservative tail removal can
undercount an already confirmed member after a later append/pop, and the flag
remains set through guard release. Tests must exercise both and the
before-flag, after-flag/before-call and after-normal-return boundaries.
Original narrower proof wording is replaced, not retained as a competing rule.
Stable qualified PR123 remains a prerequisite; its new source3aad561f is still
in hosted/native qualification and no claim is transferred from predecessor121.

## EP-A1 prerequisite receipt

Adopt PR123 at 7931debeb5c166e64804dabdfdb0276010ec9daa. Only the parent
programme plan changed since 3aad561f6485ccfcbaa6655cededabea704824e2. The
latter passed CI, Act, mount and required Cargo run 52583788398 with 25 running
cases across five certified versions. Scoped review 8195777610 and
documentation confirmation 8195934315 cover that subset. The saved Unit
Architecture check still needs reconciliation before merge. Neither the
programme nor the next integrated candidate inherits a pass from this receipt.

## EP-A2W witness lifetime correction before native qualification

Inspection after integration found that the adopted gate harness uses poll,
wait and a second unconditional group stop after reaping. This invalidates its
original-child authority. Its alternate-directory launch also inherits the
controller environment. Do not run this harness as inherited, even for a
negative control. The accounting repair is independent. Its current focused
cases pass, but native acceptance and the complete milestone remain open.

Before any real gate case, reuse cargo_witness_process.prepare, exited,
wait_exited and stop. Only one waiter owns the unreaped session leader. No
poll, reaping wait or communicate before the single finally stop. Keep the
caller inside that scope through its last non-reaping observation. Observe
early status with waitid and WNOWAIT and take at most 4096 bytes of diagnostic
output without blocking. Wait for normal exit without reaping, then require the
original exit status zero after teardown. Preserve the first failure and any
teardown failure together. Retain existing gate timeouts, seven invocation
shapes, live veto and post-exit positive control. Share the existing Crate
launch environment through a private test-only extraction for alternate
directories. Keep the same worktree target and build directories, pinned
compiler, offline mode, single job and exact manifest argument spellings. No
production port or runtime change.

Use inert process doubles first to reject premature reaping, omitted stop,
duplicate stop, success on nonzero exit and loss of the primary exception.
Exercise hang, early exit, observation failure, body failure and successful
release. Retain actual owned process and pipe-holder controls for normal,
exceptional, early-exit and timeout paths. Require guard observations before
stop, closed streams and reaped leader, and no surviving fixture child. Keep
direct-launch tests compiler-free and verify the explicit environment and
prepare-before-launch ordering. Mutate copies only with doubles for unsafe
teardown faults. Reuse predecessor tests for lost authority and bounded
recovery. Require three failing runs per planted fault with passing controls.
Only then run the full gates and hosted Cargo matrix in EP-A3.

This bounded correction owns at most 160 additional net test lines in existing
witness/support modules, no new module, production, configuration or API
change. It is separate from the 200-line interruption repair. Keep the original
tests and do not weaken their assertions. Stop native qualification on
uncertain process retirement or unavailable platform evidence. Preserve the
unrepaired stopped branch for comparison and report any budget change.

## EP-A2 and EP-A2W reconciliation

The forward merge b485956a retained both documentation histories. The old
caller failed 40 of the initial 48 guarded cases. The first release hook also
interrupted too soon. Correct that hook and add pre-directory cases. The final
52 guarded cases passed on Python 3.14.10. Accounting uses 197 net test lines
and removes more production code than it adds. The private control receipt
controls126-hntt74g0/receipt.json records three passing baseline, failing
mutant and passing restoration cycles per fault. Lookup by old path, retained
tail and empty failure as preservation failed 30, 42 and 26 cases. The order
and veto suite test_group_attempt rejects skipped identity, scope, evidence,
mount, access time, build, running, listing, time and guard checks. Its general
rows missed the refusal mutant. The dedicated refusal suite rejects it at
found-changed and still-unread. The built suite owns real guard and removal
positives. The static unreachability suite plants an import. Full integrated
gates and native execution remain outstanding.

Review 8203040614 supersedes the earlier post-stop status and single-read
proposals. Observe release status with WNOWAIT before teardown. Reject nonzero,
signalled and prematurely reaped leaders, even a cached zero. Test simultaneous
nonzero exit and teardown failure with both errors visible. Use one original
waiter per child. In the gate body only, mark a controlled nested launch
context. Nested prepare still checks default disposition but does not rewrite
it. Outside this context preparation keeps its original reset. Require this in
a test with two nested commands. The original leader must remain observable
after them.

Drain the merged pipe throughout the gate with a bounded non-blocking reader
and a stop event. Keep at most 4096 bytes. Transfer sole pipe ownership from
Popen to this reader before waiting so communicate cannot buffer the rest. End
the reader with a bounded join, close the pipe and always attempt group
teardown, including setup failure. Check diagnostics on early exit, floods
larger than the pipe before and after release, a descendant holding the pipe,
early reap with no late signal, release, observation and body exceptions,
original exception identity and single stop. Test the exact argv, cwd,
environment, session and preparation order for each of the seven launches. Keep
Crate.start unchanged for its callers. Share its launch internals.

The earlier 160-line estimate did not allow for the additional continuous drain
and nested-launch protocol. Revise the EP-A2W ceiling before execution to 320
net test/support lines across existing modules only, each below 400. No new
module, configuration, production change or weakening of controls. All other
budgets remain. Recheck this adjustment before implementation.

### Nested authority correction from 8203103835

Use a private nested-command path only inside this gate. Share the launch
implementation, checking the default disposition without resetting it for each
nested launch. Each nested child owns a separate session and uses the same
bounded reader, non-reaping exit check and single group stop as the outer
child. Never call Crate.finish inside the held interval. Preserve the ordinary
command's profile-wait and build-target checks. Refuse truncated nested
diagnostics rather than miss a wait. Test a harmless nested leader whose
descendant closes its pipe and survives until the stop. Observe its actual
retirement before the controlled driver's fallback. The ordinary post-gate
rebuild keeps the existing Crate path.

Retain the original exception during cleanup. Attempt the single stop, bounded
reader join, pipe close and reader error reporting independently using the
existing witness failure collector. A lone primary failure keeps its identity.
Aggregate multiple errors without losing the primary. An incomplete reader or
lost original authority fails qualification. Exercise simultaneous body, stop
and reader failures. This correction supersedes nested calls through
Crate.finish and leaves unrelated callers unchanged.

## EP-A2W source receipt and EP-A3 local gates

The seven inert gate cases failed against the inherited harness. The corrected
caller retains the leader through waitid status observation and a single group
stop. The original driver also verifies a descendant that closes its output
descriptors. The nested command path checks the existing default disposition
and shares Crate launch internals. All seven argument shapes are checked
independently. The target-dir expectation was corrected to retain its joined
options. A real flood runs on both sides of release. The witness correction
uses 313 net test lines, within 320.

Three cycles per fault in witness126-1ty1ex3a/receipt.json each passed
beforehand and after restoration. Premature poll, omitted stop, duplicate stop,
accepting nonzero status, lost primary, lost reader error and nested signal
reset failed 7, 9, 9, 2, 2, 1 and 1 inert cases respectively. CodeScene
reported no new findings after simplifying reader ownership. The integrated
Python 3.14.10 gate passed 3227 tests with 757 skips and six snapshots.
Formatting, types, lint, audit, Markdown and Nixie passed. The project itself
is unavailable on PyPI for audit. Hosted Cargo and whole delivery review remain
necessary. No host acceptance fixture ran.

## EP-A3 review correction

Source assessment 8203597743 independently confirmed all four hosted runs on
5ee85f7b. Cargo run 52636707750 passed seven unlocked and five running cases on
each certified version. Cargo 1.100.1 skipped two separate lock cases. Stable
drift skipped. The native log has SHA256
e91bf20fe0ece6afe200a523f1d0f57ab20766e565bb8bf8259bb52430f2e7d4.

Before closing this milestone, add three paths to the existing Cargo workflow
filter for the attempt and its two support modules. This narrow configuration
exception changes no command or admission limit. Clarify the predecessor
docstring and programme on empty exceptional records. Extend the inert gate
table with a killed leader, checking negative status and continued teardown.
Require failure when the status sign is lost, rerun local gates and refresh
hosted evidence on the corrected revision. Preserve all other ceilings.

## EP-A3 qualification receipt

The source at 244d83e9181dc45cac7e4992a718829892af1ea3 includes all three
corrections, confirmed by source assessment 8203724047. The sign inversion
control failed three times with passing controls on each side. All seven local
gates passed with 3228 tests passing, 757 skips and six snapshots. CodeScene
reported no staged findings. Hosted CI 52639094417, Act 52639094373, mount
52639094453 and Cargo 52639095195 passed. Each certified version passed seven
unlocked and five running cases. The first four passed 133 each, 1.100.1 passed
145 with two separate skips and 1.94.1 passed the negative control. The
372771-byte native log has SHA256
acde901385655ef18674f0ada9ce92ce08d49b77bba0ee7a46bd7eb6b2e53ac7. This receipt
changes documentation only. Formal review, fresh required checks and the
remaining programme layers are separate obligations.

## Review 8215234856

The early constraint in the programme contradicted Table 2. Use entry into the
remover as the boundary for exceptional exits, even with an empty confirmed
prefix. A normal refusal still follows the table. This correction changes no
runtime behaviour. At f47d116e the seven gates passed with 3228 tests, 757
skips and six snapshots. Recheck the documentation and hosted candidate after
the outstanding architecture discussion. Retain the original receipts against
their own revisions.

## EP-A4. Generated interruption positions

Assessment 8215311781 identified an untested range in the existing real guard
grid. A provisional member can be one ahead of completed unlinks. If the
remover rolls it back on an OS error and cleanup then raises, dropping the last
remaining item also loses one confirmed name. For a chosen output at zero-based
position k, expect exactly k confirmed names on either side of unlink and
max(0, k - 1) after rollback. Earlier files must be absent and later files
intact. Only the after case loses the chosen file.

- [x] Reuse the private unit, real guard, syscall disturbance and attempt
  world in test_attempt_interruption. Generate zero to eight earlier and later
  outputs, both exception classes and before, after and rollback positions.
  Derive order from the fixture names independently of the remover. Check
  exception identity, released locks, the entire surviving set, recorded prefix
  and counts. Keep all 52 named examples. Record the new property in the
  inventory. No runtime, consumer or policy change.
- [x] In a private export, cap the confirmed prefix at one and require a
  generated failure between passing runs. Preserve a named longer example. Run
  the focused grid and inventory discovery, then repeat CodeScene and the seven
  ordered gates. Keep the EP-M3 histories in PR127 and avoid claiming arbitrary
  race coverage. Restore only owned fixtures on failure.

Review 8215570358 strengthens EP-A4. Pin zero, one and three earlier files for
every phase and exception class, with empty and non-empty suffixes. Check the
actual unlink order through the chosen call. A private one-name cap must fail
the longer rollback case. Keeping the uncertain tail must also fail. Scope
patches and temporary directories to individual examples, including shrinking.
Reuse the disturbance hook for observation only.

The first focused run passed 59 cases. CodeScene flagged an increase in mean
complexity. Keep the physical survivor assertion local to the generated
fixture, separate from the disposition check shared with the named grid. The
existing disk assertion covers moved parents and fixed names and cannot
represent arbitrary suffixes.

### EP-A4 qualification and review 8216191053

At 0baf4d5e all seven gates passed with 3263 passes and 728 skips. Both faulty
prefixes failed all six generated cases between clean runs. The explicit matrix
now also pins zero earlier with two later files and one earlier with no later
file. The inventory excludes counts above eight. PR123's CI-only successor
6b03f6f0 has the same tree as 7931debe. Its join changed no bytes. Repeat both
private controls and the ordered gates.

### EP-A5. Interrupt lookup before the remover call

Review 8216665085 distinguished the entry mock, which runs inside the remover,
from the preceding attribute lookup. After creating the ports, use a raising
property for the remove slot. Its lookup follows the progress flag and precedes
the call. With both exception classes and both fixture sizes require one failed
attempt, an empty confirmed prefix, unchanged outputs, the same exception and
free locks. Keep the existing entry cases. In a private copy move the lookup
before the flag. The four new cases must fail while the four entry cases still
pass. Restore, run the interruption suite and repeat the seven gates. No
runtime hook or deletion change.

### EP-A5 receipt

At 07cf6feff569f7f1376deb1a237a6b01ec6e3d2d over 6b03f6f0 all eight lookup and
entry cases passed. Moving the lookup before the flag failed the four lookup
cases and left the four entry controls passing. Restoration passed all eight.
Formatting, type checking, lint, tests, audit, Markdown including spelling and
Nixie passed. The suite reported 3,267 passes, 728 skips and six snapshots.
Hosted CI, Act, mount and Cargo jobs passed. The drift job skipped. Review
8217374077 found no remaining source-test gap. Keep EP-A3 open pending the
separate architecture checks.

### Architecture clarification

The application operation consumes the shared target checks and the
attempt-specific adapters described in the developers' guide. A group cannot
rely on either the whole-target lock probe or its activity getter. Neither
supplies the acquired guard or A2 evidence. Keep the reuse decision above. The
guarded time check follows the live second listing because only then is the
elapsed time under the lock known. Liveness of the locks and a fresh listing
after refusal determine whether a sibling may proceed. The attempt-order and
refusal tests exercise these interactions directly.

## Coordinated A6 adapter for PR123

Review 8218869759 on PR123 identified a dependency of roadmap 3.1.2.
AttemptPorts.running is a Boolean veto. A truth test on a plain enum would veto
even a clear observation. Retain the port and every injected caller. Use a
private default adapter, confined to the attempt module, to consume the new
result. Only NO_MATCH may continue. MATCH and UNKNOWN both preserve the group
and stop this target for the existing active-build reason. The profile guard,
last-use evidence, revalidation and lock order remain mandatory.

- [ ] Join the reviewed result from PR123 once. Preserve this branch's
  connection to the attempt. Keep the prior pair available until both gates
  pass. Document the projection in the developers' guide and retain the
  predecessor's A6 addendum. No second process walk or output change.
- [ ] Drive each verdict through the default adapter with the existing World
  and an injected observation. Require both listing and removal only for
  NO_MATCH. Assert the recorded reason and stop scope. In private copies use
  enum truthiness and ignore UNKNOWN. Each must fail its own control between
  passing runs. Limit the adapter and test to 50 changed Python lines.
- [ ] Repeat the attempt, process, behavioural and inventory controls,
  CodeScene and seven gates. Review the actual parent and hosted evidence. Keep
  this draft and its successors unmerged if veto behaviour differs or either
  inspection or removal can be skipped on the successful control.

The join takes d911a692. The query matches that parent. All 205 focused cases
passed, including the inventory check for 91 properties and the ordered
observations. The private rehearsal used the same query and adapter bytes.
Using enum truthiness failed only NO_MATCH. Preserving only MATCH failed only
UNKNOWN. Each restoration passed all three attempt cases. The adapter and tests
changed 39 Python lines. This is an internal A6 projection and grants no new
authority.

CodeScene reports mean cyclomatic complexity of 4.71 in group_attempt over
seven functions. The pre-join mean was 5.33. This remains above four. Keep the
projection at the attempt port and reserve any decomposition of the attempt for
a separate refactor with its original fault controls.

### EP-A6 resolution follow-up

Checkpoint fb533e51 passed all seven local gates with 3,274 passes, 728 skips
and six snapshots. Join PR123 at cb57b19f. Retain its query and filesystem
controls byte for byte. Retain this branch's local Boolean projection. The
combined focused run passed 245 cases. Four independent omissions or changes to
enum truthiness, uncertainty, strict resolution and literal matching each
failed one of three controls between passes. No new command route is added.
