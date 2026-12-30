# Carry qualified attempts into the normal sweep

Roadmap 3.2.1. Adopt the original [normal-mode plan](marathon-3-2-1.md) and
04f0d607249573b5fe8c75d9ed05d357350b16c9 without rewriting the stopped worktree
or its history. This plan supplements the original milestones. PR130 targets
PR129. Require a source-qualified recovery revision with executed real Cargo
rows. The standing owner authorization covers review and execution, excluding a
change to oldest-first order or the lease limits. Design sections 9.1 and 11
and ADR001 as amended and ADR002 govern.

## Proof sketch and scope

The frozen selection partitions the original group positions by filesystem and
reclaim unit. The unit-batched order keeps each unit contiguous. Removing a
whole candidate from the execution prefix cannot add a position to this
partition. Its unit remains vetoed even after a failed deletion. On normal
return every remaining position records an outcome. On an exception this claim
covers only the visited prefix. Each attempted removal requires one exclusive
unit lease and an acquired profile guard. Profile and target stops are keyed
independently. Every failed attempt may have mutated the filesystem, even if
its confirmed prefix is empty. Usage refresh must depend on state. Keep the
original exception and release both guards. A change to the current reclaim
unit or to required evidence must preserve the affected material.

An unchanged slow first group can exhaust the same time bound repeatedly.
Reproduce this on two consecutive sweeps using a deterministic clock, prove the
suffix stays intact and document the consequences. This is a known unmet
progress requirement. Retain both the veto and the fixed order. Measure real
incidence in 4.2.2. The original plan records alternatives. No skipping hint,
second batch or rollback change is authorized. Keep the roadmap open while this
question remains. Continue independent accounting and pressure work with the
conservative outcome.

## Milestones

- [x] EP-N1. Review the original plan and code against PR129, including
  updated interruption semantics. Verify published head and exact parent,
  challenge this plan, then merge once. Carry the original configuration,
  invocation lock and dormant-by-default command boundary. No unrelated
  refactoring or new dependency.
- [x] EP-N2. Reproduce a zero-confirmed post-unlink interruption through the
  composed group path. Confirm disk changes separately, usage refresh, original
  exception and release. Exercise the repeated deadline and a faster successful
  control. Recheck both layouts, mixed-age and busy units, invalidated whole
  selection, sibling veto, two filesystems, global cap, no additional
  inventory, no opt-in, preview and two-value results. Plant ignored
  failed-state, lost veto, skipped guard, extra batch and ignored stop faults
  on private copies with passing controls on each side. Keep partial pressure
  and richer reporting in PR132 and PR131.
- [x] EP-N3. Verify installed wheel provenance, command behaviour, real Cargo
  and rebuild against this exact source with existing admitted disposable
  fixtures. Keep prior M3 evidence revision-specific. No live account, service,
  managed root or existing target tree is a fixture. Use only isolated Podman
  for account and service acceptance. Stop the affected lane on missing
  admission, uncertain custody, no capacity or incomplete teardown. Preserve
  the original checkpoint and the evidence of what ran.

The original 2200 code, 100 configuration and 300 prose churn ceilings still
apply to this PR. Recount against the actual predecessor. Start with the
existing batch and combined tests, syscall hook and usage port. No additional
production abstraction is planned. Run make fmt and make check-fmt, typecheck,
lint, test with two workers under the marathon lock, audit, markdownlint and
nixie. Check staged CodeScene findings and exact hosted CI, Act and applicable
native results. Reconcile independent review and preserve required checks
before requesting a merge. A source pass cannot establish deployment, pressure,
progress for an overlong listing or default-on readiness.

## Review 8207161467

EP-N1 remains open until a qualified PR129 source includes PR127 b9862927 and
PR126 e33dc3b6. Do not run pre-integration process witnesses against the
stopped source. Verify guards, relisting, witness lifetime, shared hooks,
branch-only changes and dependency diffs after the single merge. Require fresh
native and installed receipts. Earlier M3 covered only its old source.

Design section 11.5 requires a usage observation after an attempted group
mutation. The current usage port skips plans without a recovery watermark. For
the opt-in group path invoke the same measured refresh for COMPLETED and FAILED
even in normal mode, without changing whole-only reads or adding a normal
recovery threshold. No byte estimate is credited. An unavailable reading stops
later positions on that filesystem, withholds mode persistence and remains
visible. Compare a pressure-mode control separately in PR132. Verify the
normal-only semantics against sections 6 and 11 before execution. Check an
empty confirmed prefix after an interrupted first unlink and a failure before
mutation. Test an unreadable refresh and outer release failure while unwinding.
Preserve primary failure identity where possible and report concurrent cleanup
errors without losing the primary. Do not promise a terminal record for the
unvisited suffix when an exception escapes.

Check real inner and outer release at remover entry, after unlink and rmdir and
during inner release. Combine active, queued and post-planning writers with the
original lost-lock Cargo witness in admitted disposable fixtures. Only
cooperating writers are covered by the exclusion guarantee. Compare ordering,
state, usage timing and result unpacking with the whole-only path. Use
independent parent and unit membership expectations for an eligible descendant,
invalidated whole target, retained sibling, independent unit and second
filesystem. Check the global budget before execution and forbid refilling a
failed position. Preserve the original generated obligations.

Bring the two-sweep directed timing experiment forward into EP-N2. This does
not depend on completing 4.2.2 or change priority. The repeated six-second case
demonstrates a genuine progress limit even if representative scale measurements
find no such case. Under ADR001 and design section 11.6 an observed shortfall
needs an amendment for a policy change. Recommend a bounded one-invocation
preservation hint only after ratification. Keep the existing order, one-batch
limit and roadmap status until then.

## Review 8207252870

During EP-N2 align Figure 2 with section 11.5. Observe the getter itself for
completed and failed mutations, including an empty confirmed prefix. A refusal
before entering the remover requires no refresh. Failure to measure stops only
that filesystem and suppresses its mode write. Verify a visible warning,
another filesystem's progress and unchanged normal status without inventing
unresolved pressure. Leave the whole-only path unchanged. Normal mode has no
recovery watermark.

Exercise primary interruption at remover entry, unlink, directory removal and
inner release, alongside failing refresh and outer release. Assert identity and
visible secondary failures where the runtime permits them. The two-sweep slow
case must preserve both same-profile groups on each invocation. Contrast with a
fast control. Record this as an outstanding progress decision. No predecessor
qualification is inferred from the failed 52661840041 run.

## Directed progress result

With two eligible groups in one target and profile, the first revalidation
advanced a deterministic clock six seconds. Both attempts to sweep the
remaining positions checked only the oldest group and preserved both with
BATCH_HOLD_TIME. Each released the outer lease once. A one-second check let
both groups complete in the first sweep, leaving no second lease. This is a
controlled batch result. It establishes neither frequency nor a host timing.

Retaining oldest-first ordering unchanged preserves the current bounds but
cannot satisfy the progress requirement on this trace. Extending the lease or
immediately retrying would increase writer contention and violate the current
bounds. Recommend a separately ratified one-invocation preservation rule for
the unchanged overrun group. That would require bounded state, expiration,
fresh selection and guard checks for younger units, and evidence that stale
hints only preserve material. Do not implement it without an owner decision.

## Adopt review 8207838414 and shared callback from PR132

The actual remover can return a preservation reason after first-call refusal.
Supersede the earlier state-only proxy. Adopt the entry tracker, delayed
warning and charged measurement timing from PR132 at 44129e24 into this normal
layer. The getter is called once per entry, after profile release and before
outer lease release, even after a first-call refusal. No copied reason or
pre-entry refusal consumes an observation. Whole-only reads remain unchanged.
An unreadable observation prevents another mutation or mode write on this
filesystem. Check a second filesystem independently. Exercise these controls on
private fixtures before integration, then repeat them after adopting the
qualified prefix. Leave the real Cargo and command receipts pending.

Review 8207788043 also found three inherited Cargo workflow omissions. Include
the active build, running program and process reader modules in the native
trigger with this command integration. No job or concurrency change. The
pre-integration full suite failed two inherited unsupported-directory cases
already corrected in the incoming stack. A tracemalloc property failed once and
could not reproduce in Hypothesis or a separate run. Keep the failed receipt
and rerun all gates after the forward merge.

## Normal sweep receipt

At fa47ea190a934797e9660b5a11d0ed6b695e5b38 over PR129 f446057a, the seven
gates passed with 3403 tests, 772 skips and six snapshots. Audit excludes the
unpublished package. The merged source initially lost the original interrupt in
twelve cases. The shared exception helper preserves it across recording,
warning and release failures. All 83 focused cases passed. Three cycles with
passing controls detected each of eight faults covering failed and refused
measurements, ignored usage and profile stops, skipped guard, extra batch, lost
veto and lost primary exception. CodeScene reported mean complexity of 5.14 in
group attempt and 4.14 in group batch. Review these modules separately.

On ibara the Python 3.14.10 installed wheel had SHA-256
`812fef39a9ef2b98674c030df0dd6bb215063548609c740c9ffeb08420ea75a2`. Verified
installed module bytes and ran Cargo 1.100.1 offline with one job on private
XFS relatime storage. Build, check and test produced a per-unit fixture
occupying 24707072 bytes. Preview and rollback preserved it. Explicit pruning
removed seven files from one old unit and retained 106. Ordinary build restored
the executable unit, check and test passed, and the next unchanged build
reported two fresh artefacts. The binary printed 42. The fixture was removed.
Elapsed time was 16.008 seconds with peak child resident memory of 117224 KiB.
This single serial run does not cover managed writers, the installed matrix or
scheduling. The progress decision remains open.

## Follow-up to review 8208361777

The original EP-N2 receipt distinguishes a failed measurement or outer lease
release during cancellation from a primary interruption at inner release. It
does not combine a primary remover interruption with a secondary inner release
failure. Retain the delivered primary instance and reason across that boundary
too. With no prior exception a release failure must still propagate. Do not
infer release after a second asynchronous interrupt. Preserve the original
guard's entry and exit protocol and limit any adapter to attempt unwinding. Use
the existing note convention. Add a red control after actual inner release,
including the first unlink on either side of the syscall, and check the disk
prefix, confirmed prefix, both releases and getter count.

Before advancing again, exercise generated production selection through
invalidation with an independent ancestry and unit oracle. Reconcile queued
writer and lost-lock controls with the original plan. Use private disposable
trees only. Rerun all seven gates and the installed smoke on the revised
source. Keep the previous receipts separate, and leave the progress decision
open. Forward this repair to PR131 after qualification.

## Inner release correction

Source 34861c3741ff97cef2e162041b35317602a50205 passed all seven local gates
with 3411 tests, 777 skips and six snapshots. Five combined cancellation
controls failed before the repair. The inner release fault and lost unit veto
were each detected three times between passing controls. A waiting real lease
launcher kept its own group while an independent control completed. After the
launcher exited a second command reclaimed the protected group.

All five certified Cargo versions separately passed the new real sweep test on
ibara in 74.08 seconds overall. After a gated build lost its lock names to
clean and rebuild, planning used a real pre-writer snapshot and the attempt
used fresh inspection. Every group was preserved with active-build. After the
writer exited, a group was removed and an ordinary build succeeded. This tests
the composed sweep on disposable crates with a shifted clock. It does not
establish admission through Buildlimits.

The new installed wheel had SHA-256
`af29953543ceba487d95f76e66fa1aa1cbc86899605ff8d49cc6ba7f2e46cbac`. The same
serial XFS procedure again removed seven files and retained 106. The repeat
build rewrote only debug/smoke.d as in the paired control, with unchanged
content. Both artefacts were fresh. The binary printed 42. Elapsed time was
6.877 seconds with peak child resident memory of 116532 KiB. The disposable
fixture and installation were retired.
